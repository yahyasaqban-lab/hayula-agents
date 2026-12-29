"""Cross-model adversarial judge loop for Hayula Agents.

Runs a fresh-context, read-only reviewer (optionally on a different provider/model)
to audit workspace deliverables and verification evidence before shipping.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from hayula.config import resolve_model
from hayula.providers import Provider, ProviderError, build_provider
from hayula.safety import Approver
from hayula.tools import ToolContext, Workspace, build_tools, run_tool_calls
from hayula.trace import Tracer
from hayula.verify import VerificationLedger, evaluate_finish_gate, write_report

READONLY_JUDGE_TOOLS = {"read_file", "list_dir", "find_files", "search_files"}
VALID_VERDICTS = {"ship", "needs_work", "blocked"}
VALID_SEVERITIES = {"blocker", "major", "minor"}
VALID_TRIAGES = {"open", "fixed", "rejected", "deferred"}

JUDGE_SYSTEM_PROMPT = """You are an independent, adversarial technical reviewer (Judge) for Hayula Agents.
Your job is to inspect the actual workspace files and verification ledger — NEVER trust the builder's claims blindly.
You have read-only tools (`list_dir`, `find_files`, `search_files`, `read_file`). Inspect the real artifacts before deciding.

Be strict and concrete:
- Flag missing requirements, broken edge cases, security/safety bugs, unhandled errors, or unverified claims.
- Classify every finding by severity:
  - "blocker": broken core behavior, security vulnerability, or missing core ask; cannot ship.
  - "major": significant bug, misleading output, or missing critical test/edge case.
  - "minor": polish, style, or small improvement that does not block shipping.
- Set verdict to:
  - "ship": all asks work, no open blocker/major issues.
  - "needs_work": fixable issues exist before shipping.
  - "blocked": fundamental flaw or missing deliverable.

When ready, reply with JSON ONLY (no markdown prose outside the JSON object):
{
  "verdict": "ship" | "needs_work" | "blocked",
  "summary": "1-2 concise sentences summarizing your judgment",
  "findings": [
    {
      "id": "F1",
      "severity": "blocker" | "major" | "minor",
      "area": "code" | "tests" | "ux" | "security" | "spec",
      "file": "relative/path/or/empty",
      "issue": "specific problem observed",
      "fix": "concrete action to fix it",
      "triage": "open"
    }
  ]
}"""


@dataclass
class JudgeFinding:
    id: str
    severity: str = "minor"
    area: str = "code"
    file: str = ""
    issue: str = ""
    fix: str = ""
    triage: str = "open"
    reason: str = ""


@dataclass
class JudgeVerdict:
    round: int
    model: str
    verdict: str  # ship | needs_work | blocked
    summary: str
    findings: list[JudgeFinding] = field(default_factory=list)
    self_judged: bool = False
    raw_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("raw_text", None)
        return d

    @property
    def severe_open(self) -> list[JudgeFinding]:
        return [
            f
            for f in self.findings
            if f.severity in ("blocker", "major") and f.triage == "open"
        ]


def parse_judge_verdict(text: str, *, round_num: int, model: str, self_judged: bool = False) -> JudgeVerdict:
    """Parse structured JSON judgment. Fails closed (needs_work) if output is unparseable."""
    raw = (text or "").strip()
    candidate = raw
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL)
    if fence:
        candidate = fence.group(1).strip()
    start, end = candidate.find("{"), candidate.rfind("}")
    data: dict[str, Any] | None = None
    if start >= 0 and end > start:
        try:
            parsed = json.loads(candidate[start : end + 1])
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            data = None

    if data is None:
        return JudgeVerdict(
            round=round_num,
            model=model,
            verdict="needs_work",
            summary="Judge response was not valid JSON; failing closed.",
            findings=[
                JudgeFinding(
                    id="F1",
                    severity="major",
                    area="spec",
                    issue="Judge returned unstructured output instead of valid JSON verdict.",
                    fix="Re-run judge or use a stronger model for judge.provider/judge.model.",
                    triage="open",
                )
            ],
            self_judged=self_judged,
            raw_text=raw,
        )

    verdict = str(data.get("verdict") or "needs_work").strip().lower()
    if verdict not in VALID_VERDICTS:
        verdict = "needs_work"
    summary = str(data.get("summary") or "").strip() or f"Judge verdict: {verdict}"
    findings: list[JudgeFinding] = []
    for idx, item in enumerate(data.get("findings") or [], start=1):
        if not isinstance(item, dict):
            continue
        sev = str(item.get("severity") or "minor").strip().lower()
        if sev not in VALID_SEVERITIES:
            sev = "minor"
        tri = str(item.get("triage") or "open").strip().lower()
        if tri not in VALID_TRIAGES:
            tri = "open"
        issue = str(item.get("issue") or "").strip()
        if not issue:
            continue
        findings.append(
            JudgeFinding(
                id=str(item.get("id") or f"F{idx}").strip(),
                severity=sev,
                area=str(item.get("area") or "code").strip().lower(),
                file=str(item.get("file") or "").strip(),
                issue=issue,
                fix=str(item.get("fix") or "").strip(),
                triage=tri,
                reason=str(item.get("reason") or "").strip(),
            )
        )

    # Enforce consistency: open blocker/major findings cannot carry a "ship" verdict
    if verdict == "ship" and any(f.severity in ("blocker", "major") and f.triage == "open" for f in findings):
        verdict = "needs_work"

    return JudgeVerdict(
        round=round_num,
        model=model,
        verdict=verdict,
        summary=summary,
        findings=findings,
        self_judged=self_judged,
        raw_text=raw,
    )


def build_judge_config(cfg: dict) -> tuple[dict, bool]:
    """Return (judge_cfg, self_judged). Uses cfg['judge'] overrides when configured."""
    jcfg = cfg.get("judge") or {}
    builder_provider, builder_model = resolve_model(cfg)
    judge_cfg = copy.deepcopy(cfg)
    if jcfg.get("provider"):
        judge_cfg["model"]["provider"] = jcfg["provider"]
        if not jcfg.get("model"):
            judge_cfg["model"]["model"] = None
    if jcfg.get("model"):
        judge_cfg["model"]["model"] = jcfg["model"]
    if jcfg.get("base_url"):
        judge_cfg["model"]["base_url"] = jcfg["base_url"]
    judge_provider, judge_model = resolve_model(judge_cfg)
    self_judged = (judge_provider, judge_model) == (builder_provider, builder_model)
    return judge_cfg, self_judged


def run_judge_round(
    cfg: dict,
    *,
    task: str,
    builder_summary: str,
    workspace: Workspace,
    round_num: int = 1,
    prior_rounds: list[dict[str, Any]] | None = None,
    judge_provider: Provider | None = None,
    provider_factory: Callable[[dict], Provider] | None = None,
    tracer: Tracer | None = None,
    max_steps: int = 8,
) -> JudgeVerdict:
    """Execute one fresh-context, read-only adversarial review round."""
    judge_cfg, self_judged = build_judge_config(cfg)
    if judge_provider is None:
        if provider_factory is not None:
            judge_provider = provider_factory(judge_cfg)
        else:
            judge_provider = build_provider(judge_cfg)
    else:
        # Compare label against builder config when injected (e.g. tests or custom callers)
        bp, bm = resolve_model(cfg)
        self_judged = judge_provider.label == f"{bp}/{bm}"

    # Build strictly read-only workspace tools for the judge
    ro_cfg = copy.deepcopy(judge_cfg)
    ro_cfg["tools"]["enabled"] = ["filesystem"]
    ctx = ToolContext(config=ro_cfg, workspace=workspace, approver=Approver("never"), depth=1)
    tools = [t for t in build_tools(ctx) if t.name in READONLY_JUDGE_TOOLS]
    tool_map = {t.name: t for t in tools}

    ledger_status = VerificationLedger(workspace.root).status()
    prior_text = ""
    if prior_rounds:
        prior_text = "\n\nPRIOR JUDGE ROUNDS (verify whether previous findings were actually fixed):\n" + json.dumps(
            prior_rounds, ensure_ascii=False, indent=2
        )[:6000]

    user_prompt = (
        f"ORIGINAL TASK:\n{task}\n\n"
        f"BUILDER SUMMARY (untrusted — verify against real files):\n{builder_summary[:4000]}\n\n"
        f"VERIFICATION LEDGER STATUS (deterministic):\n{json.dumps(ledger_status, ensure_ascii=False, indent=2)[:4000]}"
        f"{prior_text}\n\n"
        f"This is Judge Round {round_num}. Inspect the workspace files using your read-only tools if needed, "
        "then output ONLY the JSON verdict object."
    )

    if tracer is not None:
        tracer.emit("judge_start", round=round_num, model=judge_provider.label, self_judged=self_judged)

    messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
    last_text = ""
    try:
        for _ in range(max(1, max_steps)):
            resp = judge_provider.chat(JUDGE_SYSTEM_PROMPT, messages, tools)
            messages.append(resp.as_message(judge_provider.key))
            if resp.text:
                last_text = resp.text
            if not resp.tool_calls:
                break
            results = []
            for call, res, _dur in run_tool_calls(tool_map, resp.tool_calls):
                results.append({"id": call.id, "name": call.name, "content": res.output, "is_error": not res.ok})
            messages.append({"role": "tool_results", "results": results})
    except ProviderError as e:
        verdict = JudgeVerdict(
            round=round_num,
            model=judge_provider.label,
            verdict="blocked",
            summary=f"Judge provider error: {e}",
            findings=[
                JudgeFinding(
                    id="F1",
                    severity="blocker",
                    area="spec",
                    issue=f"Judge model failed to run: {e}",
                    fix="Check judge model credentials/configuration.",
                    triage="open",
                )
            ],
            self_judged=self_judged,
        )
    else:
        verdict = parse_judge_verdict(last_text, round_num=round_num, model=judge_provider.label, self_judged=self_judged)

    out_dir = workspace.root / ".hayula"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"judge_round_{round_num}.json").write_text(
        json.dumps(verdict.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if tracer is not None:
        tracer.emit(
            "judge_result",
            round=round_num,
            model=verdict.model,
            verdict=verdict.verdict,
            summary=verdict.summary,
            findings_count=len(verdict.findings),
            severe_open=len(verdict.severe_open),
            self_judged=verdict.self_judged,
        )
    return verdict


def format_judge_feedback(verdict: JudgeVerdict) -> str:
    """Format blocker/major findings to feed back into the builder for a fix pass."""
    lines = [
        f"An independent reviewer ({verdict.model}, round {verdict.round}) rejected shipping with verdict '{verdict.verdict}'.",
        f"Summary: {verdict.summary}",
        "",
        "Fix every blocker and major finding below, re-run verification checks, then reply with what you fixed:",
    ]
    for f in verdict.severe_open or verdict.findings:
        loc = f" ({f.file})" if f.file else ""
        fix_hint = f" -> Fix: {f.fix}" if f.fix else ""
        lines.append(f"- [{f.id} · {f.severity}]{loc}: {f.issue}{fix_hint}")
    return "\n".join(lines)


def finalize_verified_run(
    root: Path,
    *,
    task: str,
    summary: str,
    judge_rounds: list[dict[str, Any]],
    models: dict[str, str],
    require_red: bool = False,
    require_checks: bool = False,
    write_html_report: bool = True,
    lang: str = "ar",
    tracer: Tracer | None = None,
) -> tuple[Any, Path | None]:
    """Run deterministic finish gate, persist REPORT.html/report.json, and emit trace event."""
    report = evaluate_finish_gate(
        root,
        task=task,
        summary=summary,
        judge_rounds=judge_rounds,
        models=models,
        require_red=require_red,
        require_checks=require_checks,
    )
    report_path: Path | None = None
    if write_html_report:
        report_path, _ = write_report(root, report, lang=lang)
    if tracer is not None:
        tracer.emit(
            "verify_finish",
            verdict=report.verdict,
            light=report.light,
            blockers=report.blockers,
            warnings=report.warnings,
            closing_line=report.closing_line(),
            report_path=str(report_path) if report_path else None,
        )
    return report, report_path
