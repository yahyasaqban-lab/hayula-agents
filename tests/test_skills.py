import shutil
from pathlib import Path

import pytest

from hayula import cli
from hayula.agent import Agent
from hayula.safety import AllowAll, Approver
from hayula.skills import BUILTIN_DIR, SkillError, SkillRegistry, load_skill, split_front_matter, user_skills_dir
from hayula.tools import ToolContext, Workspace, _docker_cmd, build_tools
from hayula.trace import Tracer
from tests.conftest import FakeProvider, call, final, tool_turn


def _skill(root: Path, folder: str, text: str, files: dict | None = None) -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_bytes(text.encode("utf-8"))
    for rel, content in (files or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(content.encode("utf-8"))
    return d


SIMPLE = "---\nname: {name}\ndescription: {desc}\n---\n\n# Steps\n1. Do the thing.\n"


def _ctx(cfg, approver=None):
    ctx = ToolContext(config=cfg, workspace=Workspace(cfg["execution"]["workspace"]), approver=approver or AllowAll())
    ctx.extra["skills"] = SkillRegistry.from_config(cfg)
    return ctx, {t.name: t for t in build_tools(ctx)}


class Recorder(Approver):
    def __init__(self, answer):
        super().__init__("ask")
        self.answer, self.asked = answer, []

    def ask(self, kind, detail, reasons):
        self.asked.append((kind, detail))
        return self.answer, "" if self.answer else "denied by test"


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def test_builtin_skills_load():
    reg = SkillRegistry.from_config({})
    expected = {
        "skill-creator",
        "deep-research",
        "gemini-deep-research",
        "gemini-frontend-design",
        "nano-banana-parallax",
        "research-visuals",
        "translate-books-with-llms",
        "diagrams",
        "product-self-knowledge",
        "dataset-curation",
    }
    assert expected <= set(reg.skills)
    assert len(reg.skills) >= 121
    assert not reg.problems
    for s in reg.skills.values():
        assert s.source == "built-in" and s.instructions().startswith("#")


def test_list_skills_and_product_self_knowledge(cfg):
    _, tools = _ctx(cfg)
    assert "list_skills" in tools
    out = tools["list_skills"].run({"query": "lora"}).output
    assert "lora-finetuning" in out
    all_out = tools["list_skills"].run({}).output
    assert len([l for l in all_out.splitlines() if l.startswith("- ")]) >= 121
    facts = tools["use_skill"].run({"name": "product-self-knowledge", "file": "references/facts.md"}).output
    assert "3.2.0" in facts and "verified" in facts
    nbp = tools["use_skill"].run({"name": "nano-banana-parallax", "file": "scripts/layer_pipeline.mjs"}).output
    assert len(nbp) > 100
    rv = tools["use_skill"].run({"name": "research-visuals", "file": "scripts/nb3.py"}).output
    assert len(rv) > 100
    tb = tools["use_skill"].run({"name": "translate-books-with-llms"}).output
    assert "TranslateBooksWithLLMs" in tb and "AGPL-3.0" in tb


def test_arabic_tty_shaping_and_stream():
    import io
    from hayula.arabic_tty import ArabicTTYStream, shape_line

    assert shape_line("النظام") == "\ufee1\ufe8e\ufec8\ufee8\ufedf\ufe8d"
    assert shape_line("لا") == "\ufefb"
    shaped = shape_line("مرحبا بالعالم")
    assert shape_line(shaped) == shaped
    assert "HAYULA_SHA256" in shape_line("يُنصح بتمرير HAYULA_SHA256 من صفحة الإصدار.")

    sink = io.StringIO()
    stream = ArabicTTYStream(sink)
    stream.write("OS: termux\n")
    assert sink.getvalue() == "OS: termux\n"
    stream.write("النظام\n")
    stream.flush()
    assert "\ufee1\ufe8e\ufec8\ufee8\ufedf\ufe8d" in sink.getvalue()

    import os
    from hayula.arabic_tty import has_native_terminal_bidi, rtl_shaping_enabled
    saved_env = {k: os.environ.get(k) for k in ("TERMUX_VERSION", "TERMUX_BIDI", "HAYULA_RTL_SHAPING", "UTA_RTL_SHAPING")}
    try:
        os.environ.pop("HAYULA_RTL_SHAPING", None)
        os.environ.pop("UTA_RTL_SHAPING", None)
        os.environ["TERMUX_VERSION"] = "0.119.0"
        os.environ["TERMUX_BIDI"] = "1"
        assert has_native_terminal_bidi() is True
        assert rtl_shaping_enabled() is False
        os.environ["HAYULA_RTL_SHAPING"] = "1"
        assert rtl_shaping_enabled() is True
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_front_matter_variants(tmp_path):
    crlf = "\ufeff---\r\nname: crlf-skill\r\ndescription: Works with Windows line endings\r\n---\r\nBody\r\n"
    s = load_skill(_skill(tmp_path, "x", crlf))
    assert s.name == "crlf-skill" and s.instructions() == "Body"
    folder_named = load_skill(_skill(tmp_path, "from-folder", "---\ndescription: No name given\n---\nBody\n"))
    assert folder_named.name == "from-folder"
    arabic = load_skill(_skill(tmp_path, "ar", "---\nname: taqrir\ndescription: اكتب التقرير الأسبوعي\n---\nالخطوات\n"))
    assert arabic.description == "اكتب التقرير الأسبوعي"
    claude_style = "---\nname: pdf\ndescription: PDF tools\nlicense: Proprietary\nallowed-tools: [Bash]\n---\nUse it.\n"
    assert load_skill(_skill(tmp_path, "pdf", claude_style)).name == "pdf"  # extra keys are ignored


@pytest.mark.parametrize("text, problem", [
    ("---\nname: ok\n---\nBody\n", "description"),
    ("---\nname: Bad Name\ndescription: d\n---\nBody\n", "lowercase"),
    ("---\nname: ok\ndescription: d\n---\n\n", "no instructions"),
    ("---\nname: [unclosed\ndescription: d\n---\nBody\n", "YAML"),
    ("no front matter at all\n", "description"),
])
def test_invalid_skills_are_reported(tmp_path, text, problem):
    with pytest.raises(SkillError, match=problem):
        load_skill(_skill(tmp_path, "broken", text))


def test_user_skills_override_builtin_and_can_be_disabled(cfg, isolated_home, tmp_path):
    _skill(user_skills_dir(), "diagrams", SIMPLE.format(name="diagrams", desc="My own diagrams"))
    _skill(user_skills_dir(), "broken", "---\nname: broken\n---\nBody\n")
    extra = tmp_path / "team-skills"
    _skill(extra, "team", SIMPLE.format(name="team", desc="Team skill"))
    cfg["skills"] = {"paths": [str(extra)], "disabled": ["deep-research"]}
    reg = SkillRegistry.from_config(cfg)
    assert reg.get("diagrams").description == "My own diagrams" and reg.get("diagrams").source == "user"
    assert reg.get("team").source == str(extra)
    assert reg.get("deep-research") is None
    assert len(reg.problems) == 1 and "broken" in reg.problems[0]


def test_prompt_lists_skills_but_not_their_instructions(cfg):
    a = Agent(cfg, provider=FakeProvider([]), tracer=Tracer())
    prompt = a.system_prompt("task")
    assert "use_skill" in prompt and "- deep-research: Research a question" in prompt
    assert "# Deep research" not in prompt  # loaded only on demand


def test_skills_can_be_turned_off(cfg):
    cfg["skills"]["enabled"] = False
    a = Agent(cfg, provider=FakeProvider([]), tracer=Tracer())
    assert "use_skill" not in a.tool_map and "Skills:" not in a.system_prompt("task")


def test_front_matter_split_without_front_matter():
    assert split_front_matter("just text") == ({}, "just text")


# ---------------------------------------------------------------------------
# use_skill
# ---------------------------------------------------------------------------


def test_use_skill_loads_instructions_and_files(cfg, isolated_home):
    _skill(user_skills_dir(), "report", SIMPLE.format(name="report", desc="Write the report"),
           {"scripts/build.py": "print('built')\n", "reference.md": "# Fields\n", ".hidden": "x"})
    _, tools = _ctx(cfg)
    out = tools["use_skill"].run({"name": "report"}).output
    assert "# Skill: report" in out and "1. Do the thing." in out
    assert "- reference.md" in out and "- scripts/build.py" in out and ".hidden" not in out
    assert str(user_skills_dir() / "report") in out
    assert tools["use_skill"].run({"name": "REPORT"}).ok  # names are case-insensitive
    assert tools["use_skill"].run({"name": "report", "file": "reference.md"}).output == "# Fields\n"


def test_use_skill_refuses_files_outside_the_skill(cfg, isolated_home, tmp_path):
    _skill(user_skills_dir(), "report", SIMPLE.format(name="report", desc="d"))
    (user_skills_dir() / "secret.txt").write_text("nope")
    _, tools = _ctx(cfg)
    for bad in ("../secret.txt", str(tmp_path / "x"), "missing.md"):
        r = tools["use_skill"].run({"name": "report", "file": bad})
        assert not r.ok and "nope" not in r.output
    r = tools["use_skill"].run({"name": "nothing"})
    assert not r.ok and "deep-research" in r.output


def test_skill_scripts_are_mounted_in_the_sandbox(cfg, isolated_home, monkeypatch):
    _skill(user_skills_dir(), "report", SIMPLE.format(name="report", desc="d"), {"run.sh": "echo hi\n"})
    cfg["sandbox"]["enabled"] = True
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/docker")
    ctx, tools = _ctx(cfg)
    argv = _docker_cmd(ctx, ["true"])
    user_root = len(ctx.extra["skills"].roots) - 1
    assert f"{user_skills_dir().resolve()}:/skills/{user_root}:ro" in argv
    assert f"{BUILTIN_DIR.resolve()}:/skills/0:ro" in argv
    assert f"Skill folder: /skills/{user_root}/report" in tools["use_skill"].run({"name": "report"}).output


# ---------------------------------------------------------------------------
# save_skill
# ---------------------------------------------------------------------------


def test_save_skill_asks_first(cfg, isolated_home):
    no = Recorder(False)
    _, tools = _ctx(cfg, no)
    args = {"name": "weekly-report", "description": "Write the weekly report", "instructions": "1. Read sales.xlsx"}
    r = tools["save_skill"].run(args)
    assert not r.ok and "denied by test" in r.output and no.asked[0][0] == "skill"
    assert not (user_skills_dir() / "weekly-report").exists()

    yes = Recorder(True)
    ctx, tools = _ctx(cfg, yes)
    r = tools["save_skill"].run({**args, "files": {"scripts/sum.py": "print(1)\n"}})
    assert r.ok, r.output
    assert (user_skills_dir() / "weekly-report" / "scripts" / "sum.py").read_text() == "print(1)\n"
    out = tools["use_skill"].run({"name": "weekly-report"}).output  # usable straight away
    assert "1. Read sales.xlsx" in out and "scripts/sum.py" in out


def test_save_skill_validates(cfg, isolated_home):
    _, tools = _ctx(cfg)
    base = {"name": "ok-name", "description": "d", "instructions": "do it"}
    assert "lowercase" in tools["save_skill"].run({**base, "name": "Not OK"}).output
    assert "inside the skill folder" in tools["save_skill"].run({**base, "files": {"../evil.py": "x"}}).output
    assert "inside the skill folder" in tools["save_skill"].run({**base, "files": {"SKILL.md": "x"}}).output
    assert not (user_skills_dir() / "ok-name").exists()  # nothing written when validation fails


def test_save_skill_says_when_it_overrides_a_builtin(cfg, isolated_home):
    rec = Recorder(True)
    _, tools = _ctx(cfg, rec)
    tools["save_skill"].run({"name": "diagrams", "description": "Mine", "instructions": "x"})
    assert "override the built-in skill 'diagrams'" in rec.asked[0][1]


def test_agent_uses_a_skill_end_to_end(cfg, isolated_home):
    _skill(user_skills_dir(), "greeting", SIMPLE.format(name="greeting", desc="Greet in Arabic").replace(
        "1. Do the thing.", "Always answer with: مرحبا"))
    p = FakeProvider([tool_turn(call("use_skill", {"name": "greeting"})), final("مرحبا")])
    r = Agent(cfg, provider=p, tracer=Tracer()).run("say hi")
    assert r.status == "completed" and r.result == "مرحبا"
    assert "- greeting: Greet in Arabic" in p.calls[0]["system"]
    tool_result = p.calls[1]["messages"][-1]["results"][0]["content"]
    assert "Always answer with: مرحبا" in tool_result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_cli_new_show_install(isolated_home, tmp_path, capsys):
    assert cli.main(["skills", "new", "my-skill"]) == 0
    assert (user_skills_dir() / "my-skill" / "SKILL.md").is_file()
    assert cli.main(["skills", "new", "my-skill"]) == 1  # already exists
    assert cli.main(["skills", "show", "deep-research"]) == 0
    assert "# Deep research" in capsys.readouterr().out

    src = _skill(tmp_path / "download", "pdf-tools", SIMPLE.format(name="pdf-tools", desc="PDF helpers"),
                 {"scripts/x.py": "print()\n"})
    assert cli.main(["skills", "install", str(src)]) == 0
    assert (user_skills_dir() / "pdf-tools" / "scripts" / "x.py").is_file()
    assert cli.main(["skills", "install", str(src)]) == 1
    assert cli.main(["skills", "install", str(src), "--force"]) == 0
    bad = _skill(tmp_path / "download", "bad", "no front matter\n")
    assert cli.main(["skills", "install", str(bad)]) == 1
    capsys.readouterr()
    assert cli.main(["skills"]) == 0
    out = capsys.readouterr().out
    assert "pdf-tools  [user]" in out and "my-skill  [user]" in out
