"""The agent loop and plan mode."""

from __future__ import annotations

import json
import platform
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

from hayula.config import resolve_model, workspace_path
from hayula.i18n import LANGUAGE_RULE, SYSTEM_PROMPT
from hayula.providers import ModelResponse, Provider, ProviderError, build_provider
from hayula.safety import Approver
from hayula.tools import ToolContext, Workspace, build_tools, run_tool_calls
from hayula.trace import Tracer


@dataclass
class RunResult:
    status: str  # completed | max_iterations | timeout | refused | error | cancelled
    result: str
    run_id: str
    steps: int

    @property
    def ok(self) -> bool:
        return self.status == "completed"


def _preview(value: Any, limit: int = 300) -> str:
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return s if len(s) <= limit else s[:limit] + "…"


def _history_chars(messages: list[dict]) -> int:
    n = 0
    for m in messages:
        if m["role"] == "user":
            n += len(m["content"])
        elif m["role"] == "assistant":
            n += len(m.get("text") or "") + sum(len(json.dumps(c.arguments, default=str)) for c in m.get("tool_calls") or [])
        else:
            n += sum(len(r["content"]) for r in m["results"])
    return n


def _render_transcript(messages: list[dict], limit: int) -> str:
    lines = []
    for m in messages:
        if m["role"] == "user":
            lines.append(f"USER: {m['content']}")
        elif m["role"] == "assistant":
            if m.get("text"):
                lines.append(f"ASSISTANT: {m['text']}")
            for c in m.get("tool_calls") or []:
                lines.append(f"TOOL CALL {c.name}: {_preview(c.arguments, 1500)}")
        else:
            for r in m["results"]:
                tag = "TOOL ERROR" if r.get("is_error") else "TOOL RESULT"
                lines.append(f"{tag} {r['name']}: {_preview(r['content'], 1500)}")
    text = "\n".join(lines)
    return text if len(text) <= limit else "… [earliest steps omitted]\n" + text[-limit:]


class Agent:
    def __init__(
        self,
        config: dict,
        *,
        approver: Approver | None = None,
        tracer: Tracer | None = None,
        provider: Provider | None = None,
        provider_factory: Callable[[dict], Provider] | None = None,
        memory: Any = None,
        mcp: Any = None,
        depth: int = 0,
        cancel: threading.Event | None = None,
        max_iterations: int | None = None,
    ):
        self.config = config
        self.approver = approver or Approver(config.get("safety", {}).get("approval", "ask"))
        self.tracer = tracer or Tracer()
        self.depth = depth
        self.cancel = cancel or threading.Event()
        self._provider_factory = provider_factory
        self.provider = provider or (provider_factory(config) if provider_factory else build_provider(config, self._on_switch))
        self.memory = memory
        self.mcp = mcp
        ex = config.get("execution", {})
        self.max_iterations = int(max_iterations or ex.get("max_iterations") or 50)
        self.timeout_s = float(ex.get("timeout_minutes") or 30) * 60
        self.compact_at = int(ex.get("compact_at_chars") or 150_000)
        self.workspace = Workspace(workspace_path(config), config.get("safety", {}).get("allow_outside_workspace", False))
        self.ctx = ToolContext(
            config=config, workspace=self.workspace, approver=self.approver, memory=memory,
            spawn=self._spawn if depth == 0 else None, mcp=mcp, depth=depth,
        )
        if (config.get("skills") or {}).get("enabled", True):
            from hayula.skills import SkillRegistry

            self.ctx.extra["skills"] = SkillRegistry.from_config(config)
        self.tools = build_tools(self.ctx)
        self.tool_map = {t.name: t for t in self.tools}
        self.messages: list[dict] = []

    # -- helpers -----------------------------------------------------------

    def _on_switch(self, new: Provider, err: Exception) -> None:
        self.tracer.emit("fallback", to=new.label, error=str(err))

    def system_prompt(self, task: str = "") -> str:
        acfg = self.config.get("agent", {})
        lang = acfg.get("language") or "auto"
        base = SYSTEM_PROMPT["ar" if lang == "ar" else "en"].format(
            name=acfg.get("name") or "Hayula Agents",
            workspace=self.workspace.root,
            model=f"{self.provider.key}/{self.provider.model}",
        )
        parts = [base]
        if acfg.get("system_prompt"):
            parts.append("Role:\n" + str(acfg["system_prompt"]).strip())
        parts.append(LANGUAGE_RULE.get(lang, LANGUAGE_RULE["auto"]))
        parts.append(f"Environment: {platform.system()} {platform.machine()}, today is {date.today().isoformat()}.")
        if self.sandboxed:
            parts.append("Commands and Python run in a Docker sandbox with the workspace mounted at /workspace.")
        skills = self.ctx.extra.get("skills")
        if skills is not None and skills.prompt_section():
            parts.append(skills.prompt_section())
        if self.depth > 0:
            parts.append("You are a sub-agent working on one part of a larger task. Return a complete, self-contained answer.")
        recall_n = int(self.config.get("memory", {}).get("auto_recall") or 0)
        if self.memory is not None and task and recall_n and self.depth == 0:
            try:
                rows = self.memory.search(task, recall_n)
            except Exception:
                rows = []
            if rows:
                parts.append("Things you remembered from earlier runs (may be outdated):\n" + "\n".join(f"- {r['text']}" for r in rows))
        return "\n\n".join(parts)

    @property
    def sandboxed(self) -> bool:
        return bool(self.config.get("sandbox", {}).get("enabled"))

    def _spawn(self, tasks: list[dict]) -> list[dict]:
        workers = int(self.config.get("execution", {}).get("max_parallel_agents") or 4)

        def run_one(t: dict) -> dict:
            try:
                sub = Agent(
                    self.config, approver=self.approver, tracer=self.tracer.child(t["id"]),
                    provider_factory=self._provider_factory, memory=self.memory, mcp=self.mcp,
                    depth=self.depth + 1, cancel=self.cancel,
                    max_iterations=max(5, self.max_iterations // 2),
                )
                r = sub.run(t["task"])
                return {"id": t["id"], "status": r.status, "result": r.result}
            except Exception as e:
                return {"id": t["id"], "status": "error", "result": f"{type(e).__name__}: {e}"}

        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(tasks)))) as ex:
            return list(ex.map(run_one, tasks))

    def _compact(self, task: str) -> None:
        before = _history_chars(self.messages)
        transcript = _render_transcript(self.messages, self.compact_at)
        prompt = (
            "Summarise the progress of this agent run so the agent can continue without the full history. "
            "Keep: what has been done, key findings and data, files created (with paths), open problems, and the next steps. "
            "Be specific and concise.\n\nTRANSCRIPT:\n" + transcript
        )
        try:
            summary = self.provider.chat("You summarise agent transcripts accurately.", [{"role": "user", "content": prompt}], []).text
        except ProviderError:
            summary = ""
        if not summary.strip():
            summary = _render_transcript(self.messages[-6:], 8000)
        # Start a fresh conversation instead of editing the old one: that keeps every
        # provider's history rules (tool call/result pairing, thinking blocks) intact.
        self.messages = [{
            "role": "user",
            "content": f"{task}\n\n[Context was compacted. Summary of the work so far:]\n{summary}\n\nContinue the task from here.",
        }]
        self.tracer.emit("compaction", before_chars=before, after_chars=_history_chars(self.messages), summary=summary)

    # -- main loop ---------------------------------------------------------

    def run(self, task: str, keep_history: bool = False) -> RunResult:
        """Run a task. With keep_history, continue the previous conversation (interactive mode)."""
        provider_name, model = (self.provider.key, self.provider.model)
        self.tracer.emit(
            "run_start", task=task, provider=provider_name, model=model, depth=self.depth,
            tools=[t.name for t in self.tools], workspace=str(self.workspace.root),
        )
        system = self.system_prompt(task)
        if keep_history and self.messages:
            last = self.messages[-1]
            if last.get("role") == "assistant" and last.get("tool_calls"):
                # The last run stopped mid tool call; no provider accepts a new user turn there.
                self._compact(task)
            else:
                self.messages.append({"role": "user", "content": task})
        else:
            self.messages = [{"role": "user", "content": task}]
        started = time.monotonic()
        status, result, steps = "max_iterations", "", 0

        try:
            for step in range(1, self.max_iterations + 1):
                steps = step
                if self.cancel.is_set():
                    status, result = "cancelled", "Cancelled by the user."
                    break
                if time.monotonic() - started > self.timeout_s:
                    status, result = "timeout", f"Stopped after {self.timeout_s / 60:.0f} minutes."
                    break
                if _history_chars(self.messages) > self.compact_at:
                    self._compact(task)

                self.tracer.emit("step", n=step, max=self.max_iterations)
                try:
                    resp: ModelResponse = self.provider.chat(system, self.messages, self.tools)
                except ProviderError as e:
                    status, result = "error", str(e)
                    self.tracer.emit("error", error=str(e))
                    break
                self.messages.append(resp.as_message(self.provider.key))
                self.tracer.emit(
                    "model_response", text=resp.text, stop_reason=resp.stop_reason, usage=resp.usage,
                    tool_calls=[c.to_dict() for c in resp.tool_calls],
                )
                if resp.text:
                    result = resp.text

                if resp.stop_reason == "refusal":
                    status = "refused"
                    result = resp.text or f"The model declined this request ({resp.detail or 'no category'})."
                    break
                if not resp.tool_calls:
                    if resp.stop_reason == "max_tokens":
                        self.messages.append({"role": "user", "content": "Your reply was cut off. Continue, more concisely."})
                        continue
                    status = "completed"
                    break

                if resp.stop_reason == "max_tokens":
                    # The last tool call may be cut off: don't run anything from this turn.
                    results = [{"id": c.id, "name": c.name, "is_error": True,
                                "content": "Not run: your reply hit the output limit, so these arguments may be incomplete. "
                                           "Retry with smaller steps (for example, write large files in parts with append)."}
                               for c in resp.tool_calls]
                else:
                    results = []
                    for call, res, dur in run_tool_calls(self.tool_map, resp.tool_calls):
                        self.tracer.emit("tool_call", id=call.id, name=call.name, arguments=call.arguments)
                        self.tracer.emit("tool_result", id=call.id, name=call.name, ok=res.ok,
                                         output=res.output[:20000], duration_s=round(dur, 3))
                        results.append({"id": call.id, "name": call.name, "content": res.output, "is_error": not res.ok})
                self.messages.append({"role": "tool_results", "results": results})
        except KeyboardInterrupt:
            status, result = "cancelled", "Interrupted."
            self.tracer.emit("run_end", status=status, result=result, steps=steps)
            raise
        except Exception as e:  # never leave a run without an end event
            status, result = "error", f"{type(e).__name__}: {e}"
            self.tracer.emit("error", error=result)
        finally:
            if not keep_history:
                self.close()

        self.tracer.emit("run_end", status=status, result=result, steps=steps)
        return RunResult(status, result, self.tracer.run_id, steps)

    def close(self) -> None:
        """Release any persistent runtime resources (such as a Playwright browser session)."""
        sess = self.ctx.extra.pop("browser_session", None)
        if sess is not None:
            try:
                sess.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Plan mode
# ---------------------------------------------------------------------------

PLAN_PROMPT = """Break the task below into 2-5 sub-tasks that can be worked on independently and in parallel.
Each sub-task description must be self-contained: the worker will not see the original task.

TASK:
{task}

Reply with JSON only, in this shape:
{{"plan": [{{"id": "task_1", "description": "..."}}, {{"id": "task_2", "description": "..."}}]}}"""


def parse_plan(text: str) -> list[dict]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return []
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    steps = data.get("plan") if isinstance(data, dict) else None
    out = []
    for i, s in enumerate(steps or []):
        if isinstance(s, dict) and s.get("description"):
            out.append({"id": str(s.get("id") or f"task_{i + 1}"), "task": str(s["description"])})
    return out[:8]


class PlanAgent(Agent):
    """Plans first, runs the sub-tasks in parallel, then synthesises one answer."""

    def run(self, task: str) -> RunResult:
        self.tracer.emit("plan_start", task=task, provider=self.provider.key, model=self.provider.model)
        try:
            resp = self.provider.chat("You are a planning assistant. Output clean JSON only.",
                                      [{"role": "user", "content": PLAN_PROMPT.format(task=task)}], [])
            steps = parse_plan(resp.text)
        except ProviderError as e:
            self.tracer.emit("error", error=f"planning failed: {e}")
            steps = []
        if len(steps) < 2:
            self.tracer.emit("plan", steps=steps, note="no useful plan; running the task directly")
            return super().run(task)
        self.tracer.emit("plan", steps=steps)
        results = self._spawn(steps)
        synthesis = (
            f"Original task:\n{task}\n\nSub-agents worked on parts of it in parallel. Their results:\n"
            + json.dumps(results, ensure_ascii=False, indent=1)
            + "\n\nCombine these into the final deliverable for the original task. "
            "Fix gaps with your tools if needed, then give the final answer."
        )
        return super().run(synthesis)


class VerifiedAgent:
    """Runs builder (Agent or PlanAgent), optional cross-model adversarial Judge rounds,
    and deterministic finish gate + bilingual REPORT.html."""

    def __init__(
        self,
        config: dict,
        *,
        plan: bool = False,
        judge_provider: Provider | None = None,
        **kw,
    ):
        self.config = config
        self.builder = (PlanAgent if plan else Agent)(config, **kw)
        self.judge_provider = judge_provider

    @property
    def provider(self) -> Provider:
        return self.builder.provider

    @property
    def tracer(self) -> Tracer:
        return self.builder.tracer

    @tracer.setter
    def tracer(self, value: Tracer) -> None:
        self.builder.tracer = value

    def close(self) -> None:
        self.builder.close()

    def run(self, task: str, keep_history: bool = False) -> RunResult:
        from hayula.i18n import detect_language
        from hayula.judge import finalize_verified_run, format_judge_feedback, run_judge_round

        res = self.builder.run(task, keep_history=True)
        total_steps = res.steps
        if not res.ok:
            if not keep_history:
                self.builder.close()
            return res

        vcfg = self.config.get("verify") or {}
        jcfg = self.config.get("judge") or {}
        judge_enabled = bool(jcfg.get("enabled"))
        max_rounds = max(1, int(jcfg.get("rounds") or 1))
        judge_rounds: list[dict] = []
        judge_label = "none"

        try:
            if judge_enabled:
                for round_num in range(1, max_rounds + 1):
                    verdict = run_judge_round(
                        self.config,
                        task=task,
                        builder_summary=res.result,
                        workspace=self.builder.workspace,
                        round_num=round_num,
                        prior_rounds=judge_rounds,
                        judge_provider=self.judge_provider,
                        provider_factory=self.builder._provider_factory,
                        tracer=self.builder.tracer,
                    )
                    judge_label = verdict.model + (" (self)" if verdict.self_judged else "")
                    judge_rounds.append(verdict.to_dict())
                    if verdict.verdict == "ship" and not verdict.severe_open:
                        break
                    if round_num < max_rounds:
                        fix_prompt = format_judge_feedback(verdict)
                        fix_res = self.builder.run(fix_prompt, keep_history=True)
                        total_steps += fix_res.steps
                        res = fix_res
                        if not fix_res.ok:
                            break

            lang = detect_language(self.config)
            report, report_path = finalize_verified_run(
                self.builder.workspace.root,
                task=task,
                summary=res.result[:1000],
                judge_rounds=judge_rounds,
                models={"builder": self.builder.provider.label, "judge": judge_label},
                require_red=bool(vcfg.get("require_red", False)),
                require_checks=bool(vcfg.get("require_checks", False)),
                write_html_report=bool(vcfg.get("write_report", True)),
                lang=lang,
                tracer=self.builder.tracer,
            )
        finally:
            if not keep_history:
                self.builder.close()

        tail = [f"\n{report.closing_line()}"]
        if report.blockers:
            tail.append("Blockers:\n" + "\n".join(f"- {b}" for b in report.blockers))
        if report_path is not None:
            tail.append(f"Report: {report_path}")
        final_text = (res.result + "\n" + "\n".join(tail)).strip()
        final_status = "completed" if report.verdict == "ready_to_ship" else "verification_failed"
        return RunResult(final_status, final_text, res.run_id, total_steps)


def make_agent(config: dict, plan: bool = False, verify: bool = False, judge: bool = False, **kw) -> Agent | VerifiedAgent:
    verify_on = verify or bool((config.get("verify") or {}).get("enabled"))
    judge_on = judge or bool((config.get("judge") or {}).get("enabled"))
    if verify_on or judge_on:
        return VerifiedAgent(config, plan=plan, **kw)
    return (PlanAgent if plan else Agent)(config, **kw)


def describe(config: dict) -> str:
    provider, model = resolve_model(config)
    return f"{provider}/{model}"
