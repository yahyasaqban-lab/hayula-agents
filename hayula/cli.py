"""Command-line interface: `hayula`."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime

from hayula import __version__
from hayula.config import PROVIDERS, find_config, load_config, resolve_model
from hayula.i18n import T, detect_language
from hayula.safety import TerminalApprover

SUBCOMMANDS = ("run", "dashboard", "setup", "runs", "memory", "skills", "verify", "update", "version")
DEFAULT_REPO = "https://github.com/yahyasaqban-lab/hayula-agents"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
        except Exception:
            pass
    try:
        from hayula.arabic_tty import ArabicTTYStream, rtl_shaping_enabled

        if rtl_shaping_enabled():
            if sys.stdout.isatty():
                sys.stdout = ArabicTTYStream(sys.stdout)
            if sys.stderr.isatty():
                sys.stderr = ArabicTTYStream(sys.stderr)
    except Exception:
        pass


def _preview(v, n=160) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n] + "…"


def console_printer(t: T, quiet: bool = False):
    def show(ev: dict) -> None:
        typ, agent = ev["type"], ev.get("agent", "main")
        tag = "" if agent == "main" else f"[{agent}] "
        if typ == "step" and agent == "main" and not quiet:
            print(f"\n── {t('step', n=ev['n'], total=ev['max'])} ──")
        elif typ == "model_response" and ev.get("text") and not quiet:
            print(f"{tag}{ev['text']}")
        elif typ == "tool_call" and not quiet:
            print(f"{tag}{t('tool_call', name=ev['name'], args=_preview(ev['arguments'], 200))}")
        elif typ == "tool_result" and not quiet:
            key = "tool_ok" if ev["ok"] else "tool_err"
            print(f"{tag}{t(key, name=ev['name'], preview=_preview(ev['output']))}")
        elif typ == "compaction":
            print(t("compacted", before=ev["before_chars"], after=ev["after_chars"]))
        elif typ == "fallback":
            print(t("fallback", model=ev["to"], error=_preview(ev["error"])))
        elif typ == "plan":
            print(t("plan_steps", n=len(ev["steps"])))
            for s in ev["steps"]:
                print(f"   • [{s['id']}] {_preview(s['task'], 100)}")
        elif typ == "judge_start" and not quiet:
            print(f"\n⚖️  Judge round {ev['round']} ({ev['model']})…")
        elif typ == "judge_result" and not quiet:
            print(f"   ⚖️  Verdict: {ev['verdict']} · findings={ev['findings_count']} (severe={ev['severe_open']}) · {_preview(ev.get('summary', ''), 120)}")
        elif typ == "verify_finish" and not quiet:
            print(f"\n🛡️  {ev.get('closing_line', '')}")
        elif typ == "error":
            print(f"{tag}❌ {ev['error']}", file=sys.stderr)

    return show


def _apply_overrides(cfg: dict, args) -> dict:
    if getattr(args, "provider", None):
        cfg["model"]["provider"] = args.provider
        if not getattr(args, "model", None):
            cfg["model"]["model"] = None
    if getattr(args, "model", None):
        cfg["model"]["model"] = args.model
    if getattr(args, "yes", False):
        cfg["safety"]["approval"] = "never"
    if getattr(args, "sandbox", False):
        cfg["sandbox"]["enabled"] = True
    if getattr(args, "lang", None):
        cfg["agent"]["language"] = args.lang
    if getattr(args, "verify", False):
        cfg.setdefault("verify", {})["enabled"] = True
    if getattr(args, "require_red", False):
        cfg.setdefault("verify", {})["enabled"] = True
        cfg.setdefault("verify", {})["require_red"] = True
    if getattr(args, "judge", False) or getattr(args, "judge_provider", None) or getattr(args, "judge_model", None):
        cfg.setdefault("verify", {})["enabled"] = True
        cfg.setdefault("judge", {})["enabled"] = True
    if getattr(args, "judge_provider", None):
        cfg.setdefault("judge", {})["provider"] = args.judge_provider
    if getattr(args, "judge_model", None):
        cfg.setdefault("judge", {})["model"] = args.judge_model
    if getattr(args, "judge_rounds", None):
        cfg.setdefault("judge", {})["rounds"] = max(1, int(args.judge_rounds))
    return cfg


def _open_resources(cfg: dict):
    memory = mcp = None
    if cfg.get("memory", {}).get("enabled") and "memory" in (cfg["tools"].get("enabled") or []):
        from hayula.memory import open_store

        memory = open_store(cfg)
    if cfg.get("mcp", {}).get("servers"):
        from hayula.mcp_client import open_mcp

        mcp = open_mcp(cfg)
        for name, err in mcp.errors.items():
            print(f"warning: MCP server {name!r} failed to start: {err}", file=sys.stderr)
    return memory, mcp


def cmd_run(args) -> int:
    from hayula.agent import make_agent
    from hayula.providers import ProviderError
    from hayula.trace import Tracer

    if args.setup:
        return cmd_setup(args)
    cfg, path = load_config(args.config)
    cfg = _apply_overrides(cfg, args)
    t = T(detect_language(cfg))
    if path is None and not args.provider and sys.stdin.isatty() and cfg["model"]["provider"] == "deepseek" \
            and not os.environ.get("DEEPSEEK_API_KEY"):
        print(t("first_run"))
        cmd_setup(args)
        cfg, path = load_config(args.config)
        cfg = _apply_overrides(cfg, args)

    task = " ".join(args.task).strip()
    if not task and not args.interactive:
        print("usage: hayula \"your task\"   (or: hayula --help)")
        return 2

    approver = TerminalApprover(cfg["safety"]["approval"], t)
    memory, mcp = _open_resources(cfg)
    try:
        session = {"agent": None}  # interactive mode keeps one agent, so context carries over

        def run_once(text: str, plan: bool, keep: bool = False) -> int:
            tracer = Tracer()
            tracer.add_listener(console_printer(t, quiet=args.quiet))
            agent = session["agent"] if keep and not plan else None
            if agent is None:
                try:
                    agent = make_agent(cfg, plan=plan, approver=approver, tracer=tracer, memory=memory, mcp=mcp)
                except (ProviderError, ValueError) as e:
                    print(f"❌ {e}", file=sys.stderr)
                    return 2
                if keep and not plan:
                    session["agent"] = agent
            else:
                agent.tracer = tracer
            print(f"🐉 Hayula Agents {__version__} · {agent.provider.label} · {t('task')}: {_preview(text, 120)}")
            res = agent.run(text, keep_history=keep and not plan)
            print(f"\n{'═' * 50}\n{t('status', status=res.status)}")
            if res.result:
                print(res.result)
            print(t("run_saved", path=tracer.path))
            return 0 if res.ok else 1

        if args.interactive:
            print(t("interactive_help"))
            code = 0
            while True:
                try:
                    line = input("\n🎯 > ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if line.lower() in ("quit", "exit", "q", "خروج"):
                    break
                if not line:
                    continue
                if line.lower() in ("!new", "/new", "جديد"):
                    session["agent"] = None
                    print(t("new_conversation"))
                    continue
                plan = line.lower().startswith("!plan")
                code = run_once(line[5:].strip() if plan else line, plan or args.plan, keep=True)
            return code
        return run_once(task, args.plan)
    finally:
        if mcp:
            mcp.close()


def cmd_setup(args) -> int:
    from hayula.setup_wizard import run_wizard

    return run_wizard()


def cmd_dashboard(args) -> int:
    from hayula.dashboard.server import serve

    return serve(host=args.host, port=args.port, config_path=args.config, open_browser=not args.no_browser)


def cmd_runs(args) -> int:
    from hayula.trace import list_runs, read_events, runs_dir, valid_run_id

    if args.run_id:
        if not valid_run_id(args.run_id):
            print("invalid run id", file=sys.stderr)
            return 2
        events = read_events(runs_dir() / f"{args.run_id}.jsonl")
        if not events:
            print("run not found", file=sys.stderr)
            return 1
        if args.json:
            for e in events:
                print(json.dumps(e, ensure_ascii=False))
        else:
            show = console_printer(T(detect_language()))
            for e in events:
                show(e)
            end = next((e for e in reversed(events) if e["type"] == "run_end" and e.get("agent") == "main"), None)
            if end:
                print(f"\nstatus: {end['status']}\n{end.get('result', '')}")
        return 0
    runs = list_runs(args.limit)
    if not runs:
        print("No runs yet.")
    for r in runs:
        when = datetime.fromtimestamp(r["started"]).strftime("%Y-%m-%d %H:%M")
        print(f"{r['run_id']}  {when}  {r['status']:<14} {_preview(r['task'], 70)}")
    return 0


def cmd_memory(args) -> int:
    from hayula.memory import open_store

    cfg, _ = load_config(args.config)
    store = open_store(cfg)
    if args.action == "add":
        print(f"saved #{store.add(' '.join(args.text))}")
    elif args.action == "forget":
        ok = store.forget(int(args.text[0])) if args.text else False
        print("forgotten" if ok else "not found")
        return 0 if ok else 1
    else:
        rows = store.search(" ".join(args.text)) if args.action == "search" else store.recent(args.limit)
        for r in rows:
            print(f"#{r['id']}  {r['created']}  {r['text']}")
        if not rows:
            print("(no memories)")
    return 0


def cmd_skills(args) -> int:
    import shutil
    from pathlib import Path

    from hayula.skills import NAME_RE, SkillError, SkillRegistry, load_skill, user_skills_dir, write_user_skill

    cfg, _ = load_config(args.config)
    reg = SkillRegistry.from_config(cfg)
    if args.action == "list":
        if not (cfg.get("skills") or {}).get("enabled", True):
            print("Skills are turned off (skills.enabled: false).")
        for s in sorted(reg.skills.values(), key=lambda s: s.name):
            print(f"{s.name}  [{s.source}]\n    {s.description}")
        if not reg.skills:
            print("(no skills)")
        for problem in reg.problems:
            print(f"⚠ skipped {problem}", file=sys.stderr)
        print(f"\nYour skills folder: {user_skills_dir()}")
        return 0
    if not args.name:
        print(f"Give a skill {'folder' if args.action == 'install' else 'name'}.", file=sys.stderr)
        return 2
    if args.action == "show":
        skill = reg.get(args.name)
        if skill is None:
            print(f"No skill named {args.name!r}. Run `hayula skills` to list them.", file=sys.stderr)
            return 1
        print(f"# {skill.name}  [{skill.source}]  {skill.path}\n{skill.description}\n")
        print(skill.instructions())
        if skill.files():
            print("\nFiles: " + ", ".join(skill.files()))
        return 0
    if args.action == "new":
        name = args.name.strip().lower()
        if not NAME_RE.match(name):
            print("Use lowercase letters, digits and dashes, e.g. weekly-report.", file=sys.stderr)
            return 2
        if (user_skills_dir() / name).exists():
            print(f"{user_skills_dir() / name} already exists.", file=sys.stderr)
            return 1
        folder = write_user_skill(
            name, "TODO: one line saying what this skill does and when to use it.",
            "# " + name + "\n\nTODO: step-by-step instructions for the agent.\n")
        print(f"Created {folder / 'SKILL.md'}. Edit it, then check it with `hayula skills show {name}`.")
        return 0
    # install: copy a skill folder (for example one written for Claude) into the user's folder
    src = Path(args.name).expanduser()
    try:
        skill = load_skill(src.resolve())
    except (SkillError, OSError) as e:
        print(f"{src} is not a valid skill folder: {e}", file=sys.stderr)
        return 1
    dest = user_skills_dir() / skill.name
    if dest.exists() and not args.force:
        print(f"{dest} already exists. Add --force to replace it.", file=sys.stderr)
        return 1
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    print(f"Installed skill '{skill.name}' to {dest}.\nOnly install skills you trust: their instructions and scripts run with the agent.")
    return 0


def cmd_update(args) -> int:
    """Download a release archive, verify its SHA-256, and pip-install it. No shell piping."""
    repo = os.environ.get("HAYULA_REPO_URL", DEFAULT_REPO).rstrip("/")
    url = f"{repo}/archive/{args.ref}.tar.gz"
    print(f"Downloading {url}")
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 - fixed https URL
        data = r.read()
    digest = hashlib.sha256(data).hexdigest()
    if args.sha256:
        if digest.lower() != args.sha256.lower():
            print(f"❌ Checksum mismatch.\n   expected {args.sha256}\n   got      {digest}", file=sys.stderr)
            return 1
        print("✓ checksum verified")
    else:
        print(f"⚠ No --sha256 given; archive sha256 is {digest}")
        if not args.yes:
            print("Re-run with --sha256 <hash> from the release notes (or --yes to install unverified).")
            return 1
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as f:
        f.write(data)
        tmp = f.name
    try:
        return subprocess.call([sys.executable, "-m", "pip", "install", "--upgrade", tmp])
    finally:
        os.unlink(tmp)


def cmd_verify(args) -> int:
    from pathlib import Path

    from hayula.config import workspace_path
    from hayula.verify import VerificationLedger, evaluate_finish_gate, write_report

    cfg, _ = load_config(args.config)
    root = Path(args.workspace).expanduser().resolve() if args.workspace else workspace_path(cfg).resolve()
    root.mkdir(parents=True, exist_ok=True)
    ledger = VerificationLedger(root)
    t = T(detect_language(cfg))
    approver = TerminalApprover("never" if getattr(args, "yes", False) else cfg["safety"]["approval"], t)

    action = args.action
    if action == "status":
        st = ledger.status()
        if args.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
        else:
            if st["empty"]:
                print("No checks recorded in verify/ledger.tsv.")
            else:
                for r in st["rows"]:
                    print(f"{r['id']:<20} {r['live_state']:<10} hash={r['covers_hash'] or '-':<16} covers={r['covers']}  {r['property']}")
                print(f"\nCounts: {st['counts']}")
        return 0 if (st["all_hold"] if args.require_red else (st["all_green"] or st["empty"])) else 1

    if action == "add":
        if not args.check_id or not args.property or not args.command_str:
            print("usage: hayula verify add <id> --property '...' --covers '...' --command '...'", file=sys.stderr)
            return 2
        row = ledger.add(
            args.check_id,
            args.property,
            args.covers or ".",
            args.command_str,
            kind=args.kind or "invariant",
            note=args.note or "",
        )
        print(f"Added check '{row.id}' covering {row.covers} (hash {row.covers_hash}).")
        return 0

    if action == "run":
        if args.check_id:
            res = ledger.run(args.check_id, approver=approver, timeout=args.timeout)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                icon = "✓" if res.get("passed") else "✗"
                print(f"{icon} {res['id']} [{res.get('live_state', res.get('status'))}] exit={res['exit_code']}")
                if res.get("output"):
                    print(res["output"])
            return 0 if res.get("passed", True) else 1
        results = ledger.run_all(approver=approver, timeout=args.timeout)
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            if not results:
                print("No runnable checks in verify/ledger.tsv.")
            for res in results:
                icon = "✓" if res.get("passed") else "✗"
                print(f"{icon} {res['id']} [{res['live_state']}] exit={res['exit_code']}")
        return 0 if all(r.get("passed", False) for r in results) else 1

    if action == "red":
        if not args.check_id:
            print("usage: hayula verify red <id> [--command '...'] [--note '...']", file=sys.stderr)
            return 2
        res = ledger.run_red(
            args.check_id,
            command=args.command_str,
            approver=approver,
            timeout=args.timeout,
            note=args.note or "planted defect",
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif res["ok"]:
            print(f"✓ Recorded red proof for '{res['id']}' -> {res['red_proof']} (exit {res['exit_code']})")
        else:
            print(f"✗ {res['error']}", file=sys.stderr)
        return 0 if res["ok"] else 1

    if action == "waive":
        if not args.check_id or not args.reason:
            print("usage: hayula verify waive <id> --covers '...' --reason '...'", file=sys.stderr)
            return 2
        row = ledger.waive(args.check_id, args.covers or ".", args.reason, property_desc=args.property or "")
        print(f"Waived '{row.id}' ({row.covers}): {row.note}")
        return 0

    if action == "finish":
        judge_rounds = []
        hayula_dir = root / ".hayula"
        if hayula_dir.is_dir():
            for jp in sorted(hayula_dir.glob("judge_round_*.json")):
                try:
                    judge_rounds.append(json.loads(jp.read_text(encoding="utf-8")))
                except Exception:
                    pass
        report = evaluate_finish_gate(
            root,
            task=args.task_label or root.name,
            summary=args.summary or "",
            judge_rounds=judge_rounds,
            require_red=bool(args.require_red),
            require_checks=bool(args.require_checks),
        )
        lang = args.lang or detect_language(cfg)
        html_path, json_path = write_report(root, report, lang=lang)
        if args.json:
            out = report.to_dict()
            out["report_html"] = str(html_path)
            out["report_json"] = str(json_path)
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            print(report.closing_line())
            for b in report.blockers:
                print(f"  ✗ blocker: {b}")
            for w in report.warnings:
                print(f"  ⚠ warning: {w}")
            print(f"Report: {html_path}")
        return 0 if report.verdict == "ready_to_ship" else 1

    return 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hayula", description="Hayula Agents — autonomous AI agent")
    p.add_argument("--version", "-v", action="version", version=f"Hayula Agents {__version__}")
    sub = p.add_subparsers(dest="command")

    r = sub.add_parser("run", help="run a task (default command)")
    r.add_argument("task", nargs="*")
    r.add_argument("--config", "-c")
    r.add_argument("--plan", "-p", action="store_true", help="plan first, run sub-tasks in parallel")
    r.add_argument("--interactive", "-i", action="store_true")
    r.add_argument("--yes", "-y", action="store_true", help="don't ask before risky commands")
    r.add_argument("--sandbox", action="store_true", help="run commands and code in Docker")
    r.add_argument("--provider", choices=sorted(PROVIDERS))
    r.add_argument("--model")
    r.add_argument("--lang", choices=["auto", "ar", "en"], help="reply language")
    r.add_argument("--quiet", "-q", action="store_true", help="only print the final answer")
    r.add_argument("--verify", action="store_true", help="enable deterministic verification ledger, finish gate, and REPORT.html")
    r.add_argument("--require-red", action="store_true", help="require failing-run (red) proof for every check")
    r.add_argument("--judge", action="store_true", help="run fresh-context adversarial judge after building")
    r.add_argument("--judge-provider", choices=sorted(PROVIDERS), help="override provider for the adversarial judge")
    r.add_argument("--judge-model", help="override model for the adversarial judge")
    r.add_argument("--judge-rounds", type=int, help="max adversarial judge/fix rounds (default: 1)")
    r.add_argument("--setup", action="store_true", help=argparse.SUPPRESS)
    r.set_defaults(fn=cmd_run)

    d = sub.add_parser("dashboard", help="open the local web dashboard")
    d.add_argument("--host", default="127.0.0.1")
    d.add_argument("--port", type=int, default=5050)
    d.add_argument("--config", "-c")
    d.add_argument("--no-browser", action="store_true")
    d.set_defaults(fn=cmd_dashboard)

    s = sub.add_parser("setup", help="interactive setup")
    s.set_defaults(fn=cmd_setup)

    h = sub.add_parser("runs", help="list past runs, or show one")
    h.add_argument("run_id", nargs="?")
    h.add_argument("--limit", type=int, default=20)
    h.add_argument("--json", action="store_true")
    h.set_defaults(fn=cmd_runs)

    m = sub.add_parser("memory", help="list, search, add or forget memories")
    m.add_argument("action", choices=["list", "search", "add", "forget"], nargs="?", default="list")
    m.add_argument("text", nargs="*")
    m.add_argument("--limit", type=int, default=20)
    m.add_argument("--config", "-c")
    m.set_defaults(fn=cmd_memory)

    k = sub.add_parser("skills", help="list, show, create or install skills")
    k.add_argument("action", choices=["list", "show", "new", "install"], nargs="?", default="list")
    k.add_argument("name", nargs="?", help="skill name (show, new) or folder (install)")
    k.add_argument("--force", action="store_true", help="install: replace an existing skill")
    k.add_argument("--config", "-c")
    k.set_defaults(fn=cmd_skills)

    vf = sub.add_parser("verify", help="manage verification ledger, red proofs, finish gate, and REPORT.html")
    vf.add_argument("action", choices=["status", "add", "run", "red", "waive", "finish"], nargs="?", default="status")
    vf.add_argument("check_id", nargs="?", help="check id (add, run, red, waive)")
    vf.add_argument("--workspace", "-w", help="project/workspace directory (default: configured workspace)")
    vf.add_argument("--property", help="one-sentence property this check proves")
    vf.add_argument("--covers", help="comma-separated relative files or dirs covered by this check")
    vf.add_argument("--command", dest="command_str", help="command to execute")
    vf.add_argument("--kind", default="invariant", help="invariant | unit | integration | contract | e2e | security")
    vf.add_argument("--reason", help="waiver reason")
    vf.add_argument("--note", help="optional note")
    vf.add_argument("--task", dest="task_label", help="task title for finish report")
    vf.add_argument("--summary", help="summary text for finish report")
    vf.add_argument("--timeout", type=int, default=120)
    vf.add_argument("--require-red", action="store_true")
    vf.add_argument("--require-checks", action="store_true")
    vf.add_argument("--lang", choices=["ar", "en"])
    vf.add_argument("--yes", "-y", action="store_true", help="run verification commands without interactive prompts")
    vf.add_argument("--json", action="store_true")
    vf.add_argument("--config", "-c")
    vf.set_defaults(fn=cmd_verify)

    u = sub.add_parser("update", help="update from a verified release archive")
    u.add_argument("--ref", default=f"v{__version__}", help="release tag (default: current version)")
    u.add_argument("--sha256", help="expected SHA-256 of the archive")
    u.add_argument("--yes", "-y", action="store_true")
    u.set_defaults(fn=cmd_update)

    v = sub.add_parser("version")
    v.set_defaults(fn=lambda a: print(f"Hayula Agents {__version__}") or 0)
    return p


def normalise_argv(argv: list[str]) -> list[str]:
    """Keep the old interface working: `hayula "task"`, `hayula --plan "task"`, `hayula --setup`."""
    if not argv:
        return argv
    if argv[0] in SUBCOMMANDS or argv[0] in ("-h", "--help", "-v", "--version"):
        return argv
    if argv == ["--setup"]:
        return ["setup"]
    return ["run", *argv]


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    argv = normalise_argv(list(sys.argv[1:] if argv is None else argv))
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "fn", None):
        parser.print_help()
        return 0
    try:
        return int(args.fn(args) or 0)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except FileNotFoundError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 2


# kept for `python -m hayula.cli`
if __name__ == "__main__":
    sys.exit(main())


__all__ = ["main", "build_parser", "normalise_argv", "resolve_model", "find_config"]
