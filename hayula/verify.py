"""Deterministic verification ledger, red-proof tracking, finish gate, handoff, and bilingual REPORT.html.

Lives outside the LLM so completion claims require real on-disk evidence:
- verify/ledger.tsv: hash-tracked invariants/checks (holds | stale | broken | unproven | unchecked | waived)
- verify/history.tsv: append-only execution log
- .hayula/evidence/<id>.txt: captured check outputs with digest headers
- .hayula/red/<id>.txt: failing-run ("red") proofs showing a check catches a defect
- .hayula/HANDOFF.md: stage-boundary checkpoint for resuming long runs
- .hayula/REPORT.html + .hayula/report.json: offline bilingual (AR/EN) run report

Zero third-party dependencies (Python stdlib only).
"""

from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from hayula.safety import Approver, assess_command

CHECK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".hayula", ".pytest_cache", ".ruff_cache"}
LEDGER_COLUMNS = (
    "id",
    "kind",
    "property",
    "covers",
    "covers_hash",
    "command",
    "red_proof",
    "status",
    "checked_at",
    "note",
)
HISTORY_COLUMNS = ("timestamp", "id", "action", "exit_code", "covers_hash", "status", "note")
MAX_EVIDENCE_BYTES = 20_000
MAX_EVIDENCE_LINES = 200


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bound_output(text: str) -> str:
    lines = text.splitlines()
    if len(lines) > MAX_EVIDENCE_LINES:
        lines = lines[-MAX_EVIDENCE_LINES:]
    clipped = "\n".join(lines)
    raw = clipped.encode("utf-8", errors="replace")
    if len(raw) > MAX_EVIDENCE_BYTES:
        clipped = raw[-MAX_EVIDENCE_BYTES:].decode("utf-8", errors="replace")
    return clipped


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]


def _safe_resolve(root: Path, rel: str) -> Path:
    root_res = root.resolve()
    p = Path(rel)
    target = (p if p.is_absolute() else root_res / p).resolve()
    if target != root_res and root_res not in target.parents:
        raise PermissionError(f"{rel!r} escapes workspace root ({root_res})")
    return target


def validate_check_id(check_id: str) -> str:
    cid = str(check_id or "").strip().lower()
    if not CHECK_ID_RE.match(cid):
        raise ValueError(f"Invalid check id {check_id!r}: use lowercase letters, digits, '-' or '_' (max 64).")
    return cid


def compute_covers_hash(root: Path, covers: str) -> str:
    """Compute a deterministic SHA-256 digest over comma-separated workspace-relative files/dirs."""
    root_res = root.resolve()
    items = [c.strip() for c in str(covers or "").split(",") if c.strip()]
    if not items:
        return "EMPTY"
    files: list[Path] = []
    seen: set[Path] = set()
    for item in items:
        target = _safe_resolve(root_res, item)
        if not target.exists():
            continue
        if target.is_file():
            if target not in seen:
                seen.add(target)
                files.append(target)
        elif target.is_dir():
            for dirpath, dirnames, filenames in os.walk(target):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
                for fname in sorted(filenames):
                    fp = Path(dirpath) / fname
                    try:
                        resolved = fp.resolve()
                    except OSError:
                        continue
                    if resolved != root_res and root_res not in resolved.parents:
                        continue
                    if resolved not in seen and resolved.is_file():
                        seen.add(resolved)
                        files.append(resolved)
    if not files:
        return "MISSING"
    files.sort(key=lambda p: p.relative_to(root_res).as_posix())
    h = hashlib.sha256()
    for fp in files:
        rel = fp.relative_to(root_res).as_posix().encode("utf-8")
        h.update(rel)
        h.update(b"\x00")
        h.update(fp.read_bytes())
        h.update(b"\x00")
    return h.hexdigest()[:16]


@dataclass
class CheckRow:
    id: str
    kind: str = "invariant"
    property: str = ""
    covers: str = "."
    covers_hash: str = ""
    command: str = ""
    red_proof: str = ""
    status: str = "unchecked"  # unchecked | passed | broken | waived
    checked_at: str = ""
    note: str = ""

    def to_tsv_dict(self) -> dict[str, str]:
        return {k: str(getattr(self, k, "") or "").replace("\t", " ").replace("\n", " ") for k in LEDGER_COLUMNS}

    @classmethod
    def from_tsv_dict(cls, row: dict[str, str]) -> CheckRow:
        return cls(**{k: (row.get(k) or "").strip() for k in LEDGER_COLUMNS})


@dataclass
class FinishReport:
    task: str
    verdict: str  # ready_to_ship | needs_work | blocked
    light: str  # green | yellow | red
    summary: str = ""
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    judge_rounds: list[dict[str, Any]] = field(default_factory=list)
    asks: list[dict[str, str]] = field(default_factory=list)
    try_first: list[str] = field(default_factory=list)
    models: dict[str, str] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def closing_line(self) -> str:
        builder = self.models.get("builder", "unknown")
        judge = self.models.get("judge", "none")
        checks_n = len(self.checks)
        holds_n = sum(1 for c in self.checks if c.get("live_state") in ("holds", "unproven", "waived"))
        judge_tag = f"judge={judge}" if judge != "none" else "unjudged"
        return f"hayula-verify: {self.light} light ({self.verdict}) | checks {holds_n}/{checks_n} | builder={builder} | {judge_tag}"


def _write_receipt(path: Path, header: dict[str, Any], output: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    bounded = _bound_output(output)
    digest = _sha256_text(bounded)
    meta = dict(header)
    meta["digest"] = digest
    lines = [f"# {k}: {v}" for k, v in meta.items()]
    body = "\n".join(lines) + "\n---\n" + bounded + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")
    return digest


def _verify_receipt(path: Path, expected_command: str | None = None) -> tuple[bool, str]:
    if not path.is_file():
        return False, "missing receipt file"
    text = path.read_text(encoding="utf-8", errors="replace")
    head, sep, body = text.partition("\n---\n")
    if not sep:
        return False, "malformed receipt header"
    meta: dict[str, str] = {}
    for line in head.splitlines():
        if line.startswith("# ") and ":" in line:
            k, _, v = line[2:].partition(":")
            meta[k.strip()] = v.strip()
    actual_digest = _sha256_text(body.rstrip("\n"))
    if meta.get("digest") != actual_digest:
        return False, "receipt digest mismatch (edited on disk)"
    if expected_command is not None and meta.get("command") and meta.get("command") != expected_command:
        return False, "receipt command does not match ledger command"
    return True, "ok"


class VerificationLedger:
    """Manages verify/ledger.tsv, verify/history.tsv, evidence receipts, and red proofs."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.verify_dir = self.root / "verify"
        self.ledger_path = self.verify_dir / "ledger.tsv"
        self.history_path = self.verify_dir / "history.tsv"
        self.hayula_dir = self.root / ".hayula"
        self.evidence_dir = self.hayula_dir / "evidence"
        self.red_dir = self.hayula_dir / "red"

    def load(self) -> list[CheckRow]:
        if not self.ledger_path.is_file():
            return []
        rows: list[CheckRow] = []
        with open(self.ledger_path, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for raw in reader:
                if raw.get("id"):
                    rows.append(CheckRow.from_tsv_dict(raw))
        return rows

    def save(self, rows: list[CheckRow]) -> Path:
        self.verify_dir.mkdir(parents=True, exist_ok=True)
        with open(self.ledger_path, "w", encoding="utf-8", newline="\n") as f:
            writer = csv.DictWriter(f, fieldnames=list(LEDGER_COLUMNS), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            for r in rows:
                writer.writerow(r.to_tsv_dict())
        return self.ledger_path

    def _append_history(self, check_id: str, action: str, exit_code: int | str, covers_hash: str, status: str, note: str = "") -> None:
        self.verify_dir.mkdir(parents=True, exist_ok=True)
        write_header = not self.history_path.is_file()
        with open(self.history_path, "a", encoding="utf-8", newline="\n") as f:
            writer = csv.DictWriter(f, fieldnames=list(HISTORY_COLUMNS), delimiter="\t", lineterminator="\n")
            if write_header:
                writer.writeheader()
            writer.writerow({
                "timestamp": _utc_now(),
                "id": check_id,
                "action": action,
                "exit_code": str(exit_code),
                "covers_hash": covers_hash,
                "status": status,
                "note": note.replace("\t", " ").replace("\n", " "),
            })

    def get(self, check_id: str) -> CheckRow | None:
        cid = validate_check_id(check_id)
        return next((r for r in self.load() if r.id == cid), None)

    def add(
        self,
        check_id: str,
        property_desc: str,
        covers: str,
        command: str,
        *,
        kind: str = "invariant",
        note: str = "",
    ) -> CheckRow:
        cid = validate_check_id(check_id)
        if not str(command or "").strip():
            raise ValueError("command cannot be empty")
        if not str(property_desc or "").strip():
            raise ValueError("property description cannot be empty")
        cur_hash = compute_covers_hash(self.root, covers)
        rows = self.load()
        row = CheckRow(
            id=cid,
            kind=(kind or "invariant").strip().lower(),
            property=property_desc.strip(),
            covers=covers.strip() or ".",
            covers_hash=cur_hash,
            command=command.strip(),
            red_proof="",
            status="unchecked",
            checked_at="",
            note=note.strip(),
        )
        replaced = False
        for i, existing in enumerate(rows):
            if existing.id == cid:
                rows[i] = row
                replaced = True
                break
        if not replaced:
            rows.append(row)
        self.save(rows)
        self._append_history(cid, "add", "-", cur_hash, "unchecked", note)
        return row

    def waive(self, check_id: str, covers: str, reason: str, *, property_desc: str = "") -> CheckRow:
        cid = validate_check_id(check_id)
        if not str(reason or "").strip():
            raise ValueError("waiver requires a non-empty reason")
        cur_hash = compute_covers_hash(self.root, covers)
        rows = self.load()
        row = CheckRow(
            id=cid,
            kind="waiver",
            property=property_desc.strip() or f"Waived: {reason.strip()}",
            covers=covers.strip() or ".",
            covers_hash=cur_hash,
            command="",
            red_proof="",
            status="waived",
            checked_at=_utc_now(),
            note=reason.strip(),
        )
        rows = [r for r in rows if r.id != cid] + [row]
        self.save(rows)
        self._append_history(cid, "waive", "-", cur_hash, "waived", reason.strip())
        return row

    def _exec(self, command: str, approver: Approver | None = None, timeout: int = 120) -> tuple[int, str]:
        if approver is not None:
            ok, msg = approver.check("run verification command", command, assess_command(command))
            if not ok:
                return 126, f"Blocked by approval policy: {msg}"
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self.root),
                capture_output=True,
                text=True,
                timeout=max(1, int(timeout)),
            )
            out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
            return proc.returncode, out.strip()
        except subprocess.TimeoutExpired:
            return 124, f"Command timed out after {timeout}s"

    def run(self, check_id: str, *, approver: Approver | None = None, timeout: int = 120) -> dict[str, Any]:
        cid = validate_check_id(check_id)
        rows = self.load()
        row = next((r for r in rows if r.id == cid), None)
        if row is None:
            raise KeyError(f"Unknown check id {cid!r}")
        if row.status == "waived":
            return {"id": cid, "status": "waived", "exit_code": 0, "output": row.note}

        cur_hash = compute_covers_hash(self.root, row.covers)
        rc, output = self._exec(row.command, approver=approver, timeout=timeout)
        receipt_path = self.evidence_dir / f"{cid}.txt"
        now = _utc_now()
        _write_receipt(
            receipt_path,
            {
                "id": cid,
                "command": row.command,
                "exit_code": rc,
                "covers_hash": cur_hash,
                "timestamp": now,
            },
            output,
        )
        row.covers_hash = cur_hash
        row.status = "passed" if rc == 0 else "broken"
        row.checked_at = now
        self.save(rows)
        live = self.row_state(row)
        self._append_history(cid, "run", rc, cur_hash, live, "")
        return {
            "id": cid,
            "exit_code": rc,
            "passed": rc == 0,
            "live_state": live,
            "covers_hash": cur_hash,
            "evidence": str(receipt_path.relative_to(self.root).as_posix()),
            "output": _bound_output(output),
        }

    def run_all(self, *, approver: Approver | None = None, timeout: int = 120) -> list[dict[str, Any]]:
        return [self.run(r.id, approver=approver, timeout=timeout) for r in self.load() if r.status != "waived"]

    def record_red(self, check_id: str, output: str, *, exit_code: int = 1, note: str = "planted defect") -> Path:
        cid = validate_check_id(check_id)
        rows = self.load()
        row = next((r for r in rows if r.id == cid), None)
        if row is None:
            raise KeyError(f"Unknown check id {cid!r}")
        has_fail_marker = bool(re.search(r"\b(FAIL|FAILED|ERROR|AssertionError)\b", output or "", re.IGNORECASE))
        if exit_code == 0 and not has_fail_marker:
            raise ValueError("Red proof must have a non-zero exit code or explicit FAIL output.")
        red_path = self.red_dir / f"{cid}.txt"
        _write_receipt(
            red_path,
            {
                "id": cid,
                "command": row.command,
                "exit_code": exit_code,
                "note": note,
                "timestamp": _utc_now(),
            },
            output or f"FAIL (exit {exit_code})",
        )
        row.red_proof = red_path.relative_to(self.root).as_posix()
        self.save(rows)
        self._append_history(cid, "red", exit_code, row.covers_hash, self.row_state(row), note)
        return red_path

    def run_red(
        self,
        check_id: str,
        *,
        command: str | None = None,
        approver: Approver | None = None,
        timeout: int = 120,
        note: str = "planted defect",
    ) -> dict[str, Any]:
        cid = validate_check_id(check_id)
        row = self.get(cid)
        if row is None:
            raise KeyError(f"Unknown check id {cid!r}")
        cmd = (command or row.command).strip()
        rc, output = self._exec(cmd, approver=approver, timeout=timeout)
        if rc == 0:
            return {
                "id": cid,
                "ok": False,
                "exit_code": 0,
                "error": "Red check unexpectedly passed (exit 0); a red proof must fail on a planted bug.",
                "output": _bound_output(output),
            }
        path = self.record_red(cid, output, exit_code=rc, note=note)
        return {
            "id": cid,
            "ok": True,
            "exit_code": rc,
            "red_proof": path.relative_to(self.root).as_posix(),
            "output": _bound_output(output),
        }

    def row_state(self, row: CheckRow) -> str:
        if row.status == "waived":
            return "waived"
        if row.status == "unchecked" or not row.checked_at:
            return "unchecked"
        if row.status == "broken":
            return "broken"
        try:
            cur_hash = compute_covers_hash(self.root, row.covers)
        except PermissionError:
            return "broken"
        if cur_hash != row.covers_hash or cur_hash == "MISSING":
            return "stale"
        evidence_ok, _ = _verify_receipt(self.evidence_dir / f"{row.id}.txt", expected_command=row.command)
        if not evidence_ok:
            return "stale"
        if not row.red_proof:
            return "unproven"
        try:
            red_file = _safe_resolve(self.root, row.red_proof)
        except PermissionError:
            return "unproven"
        red_ok, _ = _verify_receipt(red_file, expected_command=row.command)
        if not red_ok:
            return "unproven"
        return "holds"

    def status(self) -> dict[str, Any]:
        rows = self.load()
        enriched: list[dict[str, Any]] = []
        counts = {"holds": 0, "unproven": 0, "stale": 0, "broken": 0, "unchecked": 0, "waived": 0}
        for r in rows:
            state = self.row_state(r)
            counts[state] = counts.get(state, 0) + 1
            try:
                current_hash = compute_covers_hash(self.root, r.covers)
            except PermissionError:
                current_hash = "INVALID"
            item = asdict(r)
            item["live_state"] = state
            item["current_hash"] = current_hash
            enriched.append(item)
        all_hold = bool(enriched) and all(c["live_state"] in ("holds", "waived") for c in enriched)
        all_green = bool(enriched) and all(c["live_state"] in ("holds", "unproven", "waived") for c in enriched)
        return {
            "empty": len(enriched) == 0,
            "total": len(enriched),
            "counts": counts,
            "all_hold": all_hold,
            "all_green": all_green,
            "rows": enriched,
        }


def evaluate_finish_gate(
    root: Path,
    *,
    task: str = "",
    summary: str = "",
    asks: list[dict[str, str]] | None = None,
    judge_rounds: list[dict[str, Any]] | None = None,
    try_first: list[str] | None = None,
    models: dict[str, str] | None = None,
    require_red: bool = False,
    require_checks: bool = False,
) -> FinishReport:
    """Deterministically evaluate whether a run has sufficient proof to ship."""
    ledger = VerificationLedger(root)
    st = ledger.status()
    blockers: list[str] = []
    warnings: list[str] = []

    if st["empty"]:
        if require_checks:
            blockers.append("Verification ledger is empty (no recorded checks).")
        else:
            warnings.append("No checks recorded in verify/ledger.tsv.")
    else:
        for r in st["rows"]:
            state = r["live_state"]
            cid = r["id"]
            if state == "broken":
                blockers.append(f"Check '{cid}' is broken (last run failed).")
            elif state == "stale":
                blockers.append(f"Check '{cid}' is stale (covered files changed or evidence missing since last run).")
            elif state == "unchecked":
                blockers.append(f"Check '{cid}' has never been run.")
            elif state == "unproven":
                msg = f"Check '{cid}' passed but has no red proof (never seen failing on a planted bug)."
                if require_red:
                    blockers.append(msg)
                else:
                    warnings.append(msg)
            elif state == "waived":
                warnings.append(f"Check '{cid}' is waived: {r.get('note') or 'no reason'}")

    rounds = list(judge_rounds or [])
    if rounds:
        last = rounds[-1]
        jverdict = str(last.get("verdict") or "needs_work").lower()
        if last.get("self_judged"):
            warnings.append("Reviewed by the same model (self-judged); configure a second judge model for independent review.")
        open_severe = [
            f
            for f in (last.get("findings") or [])
            if str(f.get("severity", "")).lower() in ("blocker", "major")
            and str(f.get("triage", "open")).lower() == "open"
        ]
        if open_severe:
            blockers.append(f"Judge left {len(open_severe)} open blocker/major finding(s).")
        if jverdict == "blocked":
            blockers.append(f"Judge verdict is blocked: {last.get('summary') or 'see findings'}")
        elif jverdict != "ship":
            blockers.append(f"Judge verdict is '{jverdict}' (not 'ship').")
    else:
        warnings.append("No adversarial judge round was run.")

    closed_asks = list(asks or [])
    for a in closed_asks:
        if str(a.get("status", "")).lower() == "closed" and not str(a.get("evidence", "")).strip():
            blockers.append(f"Ask '{a.get('ask', '?')}' was marked closed without evidence.")

    if blockers:
        verdict = "blocked"
        light = "red"
    elif st["empty"] and not rounds:
        verdict = "needs_work"
        light = "yellow"
    elif any("self-judged" in w or "No adversarial judge" in w for w in warnings) and st["empty"]:
        verdict = "needs_work"
        light = "yellow"
    else:
        verdict = "ready_to_ship"
        light = "green" if (not require_red or st["all_hold"]) else "yellow"

    return FinishReport(
        task=task,
        verdict=verdict,
        light=light,
        summary=summary,
        blockers=blockers,
        warnings=warnings,
        checks=st["rows"],
        judge_rounds=rounds,
        asks=closed_asks,
        try_first=list(try_first or []),
        models=dict(models or {}),
    )


def write_handoff(
    root: Path,
    *,
    task: str,
    done: list[str],
    open_items: list[str],
    next_steps: list[str],
    verify_status: dict[str, Any] | None = None,
) -> Path:
    """Write .hayula/HANDOFF.md so a fresh session can resume cleanly."""
    root_res = Path(root).resolve()
    target = root_res / ".hayula" / "HANDOFF.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    st = verify_status if verify_status is not None else VerificationLedger(root_res).status()
    lines = [
        "# Hayula Handoff",
        f"- Updated: `{_utc_now()}`",
        f"- Task: {task.strip() or '(unspecified)'}",
        "",
        "## Done",
        *([f"- {d}" for d in done] or ["- (none recorded)"]),
        "",
        "## Open / Blockers",
        *([f"- {o}" for o in open_items] or ["- (none)"]),
        "",
        "## Verification Ledger",
        f"- Total checks: {st.get('total', 0)} · Counts: `{json.dumps(st.get('counts', {}), ensure_ascii=False)}`",
        "",
        "## Next Steps",
        *([f"1. {n}" for n in next_steps] or ["1. Review state and continue."]),
        "",
    ]
    target.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return target


def render_report_html(report: FinishReport, lang: str = "ar") -> str:
    """Render a self-contained offline bilingual (Arabic RTL / English LTR) verification report."""
    esc = html.escape
    is_ar = lang == "ar"
    light_color = {"green": "#22c55e", "yellow": "#eab308", "red": "#ef4444"}.get(report.light, "#eab308")
    verdict_en = {"ready_to_ship": "Ready to ship", "needs_work": "Needs work", "blocked": "Blocked"}.get(report.verdict, report.verdict)
    verdict_ar = {"ready_to_ship": "جاهز للشحن", "needs_work": "يحتاج عملاً", "blocked": "محجوب / متوقف"}.get(report.verdict, report.verdict)

    def _state_pill(state: str) -> str:
        colors = {
            "holds": "#16a34a",
            "unproven": "#ca8a04",
            "stale": "#ea580c",
            "broken": "#dc2626",
            "unchecked": "#64748b",
            "waived": "#0284c7",
        }
        bg = colors.get(state, "#475569")
        return f'<span class="pill" style="background:{bg}">{esc(state)}</span>'

    check_rows_html = []
    for c in report.checks:
        check_rows_html.append(
            "<tr>"
            f"<td><code>{esc(str(c.get('id', '')))}</code></td>"
            f"<td>{_state_pill(str(c.get('live_state', '')))}</td>"
            f"<td>{esc(str(c.get('property', '')))}</td>"
            f"<td><code>{esc(str(c.get('covers', '')))}</code></td>"
            f"<td><code>{esc(str(c.get('covers_hash', '') or '-'))}</code></td>"
            f"<td><code>{esc(str(c.get('red_proof', '') or '-'))}</code></td>"
            "</tr>"
        )
    if not check_rows_html:
        check_rows_html.append('<tr><td colspan="6" class="muted" data-ar="لا توجد فحوصات مسجّلة." data-en="No checks recorded."></td></tr>')

    findings_html = []
    for rnd in report.judge_rounds:
        rnum = rnd.get("round", "?")
        jmodel = rnd.get("model", "unknown")
        jverdict = rnd.get("verdict", "?")
        jsummary = rnd.get("summary", "")
        findings_html.append(
            f'<div class="judge-round"><div class="round-head">'
            f'<strong>Round {esc(str(rnum))}</strong> · <code>{esc(str(jmodel))}</code> · '
            f'<span class="pill" style="background:#334155">{esc(str(jverdict))}</span></div>'
            f'<p>{esc(str(jsummary))}</p>'
        )
        flist = rnd.get("findings") or []
        if flist:
            findings_html.append("<ul>")
            for f in flist:
                sev = esc(str(f.get("severity", "minor")))
                tri = esc(str(f.get("triage", "open")))
                issue = esc(str(f.get("issue", "")))
                loc = esc(str(f.get("file", "")))
                findings_html.append(
                    f"<li><span class='pill sev-{sev}'>{sev}</span> "
                    f"<span class='pill tri'>{tri}</span> "
                    f"{('<code>' + loc + '</code> — ') if loc else ''}{issue}</li>"
                )
            findings_html.append("</ul>")
        findings_html.append("</div>")
    if not findings_html:
        findings_html.append('<p class="muted" data-ar="لم يُشغَّل حكم مستقل في هذه الجولة." data-en="No adversarial judge ran in this run."></p>')

    blockers_html = "".join(f"<li class='blocker'>{esc(b)}</li>" for b in report.blockers)
    warnings_html = "".join(f"<li class='warn'>{esc(w)}</li>" for w in report.warnings)
    try_html = "".join(f"<li><code>{esc(cmd)}</code></li>" for cmd in report.try_first)

    return f"""<!DOCTYPE html>
<html lang="{'ar' if is_ar else 'en'}" dir="{'rtl' if is_ar else 'ltr'}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Hayula Verification Report</title>
<style>
  :root {{ --bg:#0b0f14; --card:#121922; --border:#1f2a37; --text:#e5edf5; --muted:#94a3b8; --mint:#2dd4bf; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif; background:var(--bg); color:var(--text); line-height:1.6; }}
  .wrap {{ max-width:960px; margin:0 auto; padding:24px 16px 48px; }}
  header {{ display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:20px; }}
  .brand {{ font-size:1.25rem; font-weight:800; color:var(--mint); }}
  .btn {{ background:transparent; border:1px solid var(--border); color:var(--text); padding:6px 12px; border-radius:8px; cursor:pointer; font-weight:600; }}
  .hero {{ background:var(--card); border:1px solid var(--border); border-inline-start:5px solid {light_color}; border-radius:14px; padding:18px 20px; margin-bottom:18px; }}
  .verdict {{ display:inline-block; background:{light_color}; color:#071014; font-weight:800; padding:4px 12px; border-radius:999px; font-size:0.9rem; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:18px 20px; margin-bottom:16px; }}
  h2 {{ margin:0 0 12px; font-size:1.05rem; color:var(--mint); }}
  table {{ width:100%; border-collapse:collapse; font-size:0.9rem; }}
  th, td {{ text-align:start; padding:8px 10px; border-bottom:1px solid var(--border); vertical-align:top; }}
  th {{ color:var(--muted); font-weight:600; }}
  code {{ background:#0f172a; padding:2px 6px; border-radius:6px; font-size:0.85em; direction:ltr; unicode-bidi:embed; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:0.78rem; font-weight:700; color:#fff; }}
  .sev-blocker {{ background:#dc2626; }} .sev-major {{ background:#ea580c; }} .sev-minor {{ background:#475569; }}
  .tri {{ background:#1e293b; color:var(--mint); }}
  .muted {{ color:var(--muted); }}
  .blocker {{ color:#fca5a5; }} .warn {{ color:#fde047; }}
  .closing {{ font-family:monospace; font-size:0.85rem; color:var(--muted); direction:ltr; text-align:left; margin-top:12px; }}
  .judge-round {{ border-top:1px solid var(--border); padding-top:10px; margin-top:10px; }}
  .judge-round:first-of-type {{ border-top:0; padding-top:0; margin-top:0; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">🐉 Hayula Verify</div>
    <button id="langBtn" class="btn" type="button">{'EN' if is_ar else 'عربي'}</button>
  </header>

  <section class="hero">
    <span class="verdict" data-ar="{esc(verdict_ar)}" data-en="{esc(verdict_en)}">{esc(verdict_ar if is_ar else verdict_en)}</span>
    <p><strong>{esc(report.task or 'Verification Run')}</strong></p>
    {f'<p class="muted">{esc(report.summary)}</p>' if report.summary else ''}
    <div class="closing">{esc(report.closing_line())}</div>
  </section>

  {f'<section class="card"><h2 data-ar="عوائق تمنع الشحن" data-en="Blockers"></h2><ul>{blockers_html}</ul></section>' if blockers_html else ''}
  {f'<section class="card"><h2 data-ar="تنبيهات" data-en="Warnings"></h2><ul>{warnings_html}</ul></section>' if warnings_html else ''}

  <section class="card">
    <h2 data-ar="سجل التحقق (Verification Ledger)" data-en="Verification Ledger"></h2>
    <div style="overflow-x:auto">
      <table>
        <thead><tr>
          <th data-ar="المعرّف" data-en="ID"></th>
          <th data-ar="الحالة" data-en="State"></th>
          <th data-ar="الخاصية" data-en="Property"></th>
          <th data-ar="النطاق" data-en="Covers"></th>
          <th data-ar="البصمة" data-en="Hash"></th>
          <th data-ar="إثبات الفشل (Red)" data-en="Red Proof"></th>
        </tr></thead>
        <tbody>{''.join(check_rows_html)}</tbody>
      </table>
    </div>
  </section>

  <section class="card">
    <h2 data-ar="مراجعة الحَكَم المستقل (Adversarial Judge)" data-en="Adversarial Judge Review"></h2>
    {''.join(findings_html)}
  </section>

  {f'<section class="card"><h2 data-ar="جرّب أولاً" data-en="Try First"></h2><ol>{try_html}</ol></section>' if try_html else ''}

  <footer class="muted" style="font-size:0.8rem">Generated {esc(report.created_at)} · HayulaLab</footer>
</div>
<script>
(function () {{
  let lang = document.documentElement.lang === 'ar' ? 'ar' : 'en';
  function apply() {{
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    document.querySelectorAll('[data-ar]').forEach(el => {{ el.textContent = el.getAttribute('data-' + lang); }});
    document.getElementById('langBtn').textContent = lang === 'ar' ? 'EN' : 'عربي';
  }}
  document.getElementById('langBtn').addEventListener('click', () => {{ lang = lang === 'ar' ? 'en' : 'ar'; apply(); }});
  apply();
}})();
</script>
</body>
</html>
"""


def write_report(root: Path, report: FinishReport, *, lang: str = "ar") -> tuple[Path, Path]:
    """Write .hayula/REPORT.html and .hayula/report.json."""
    root_res = Path(root).resolve()
    out_dir = root_res / ".hayula"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "REPORT.html"
    json_path = out_dir / "report.json"
    html_path.write_text(render_report_html(report, lang=lang), encoding="utf-8", newline="\n")
    json_path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return html_path, json_path
