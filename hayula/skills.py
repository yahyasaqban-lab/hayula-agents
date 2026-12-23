"""Skills: folders of instructions (and optional scripts) the agent loads when a task needs them.

A skill is a folder containing SKILL.md. The file starts with YAML front matter giving a
`name` and a one-line `description`, followed by the instructions in Markdown:

    ---
    name: deep-research
    description: Research a question across many sources and write a cited report.
    ---
    # Deep research
    ...

This is the same layout Claude uses, so Claude-style skills can be dropped in as they are.
Only names and descriptions go into the system prompt; the agent calls `use_skill` to load
the instructions, so having many skills costs little.

Skills are looked up in order, and a later one replaces an earlier one with the same name:
1. built into Hayula (hayula/builtin_skills/)
2. extra folders from `skills.paths` in the config
3. the user's own folder, ~/hayula-agents/skills/ (where `save_skill` writes)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from hayula.config import hayula_home

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_SKILL_BYTES = 200_000
MAX_DESCRIPTION = 300
MAX_PROMPT_CHARS = 16000
MAX_LISTED_FILES = 100
BUILTIN_DIR = Path(__file__).parent / "builtin_skills"


@dataclass
class Skill:
    name: str
    description: str
    path: Path  # the skill's folder
    source: str  # built-in | user | <configured folder>
    root_index: int = 0  # which skill root it came from (for sandbox mounts)

    @property
    def skill_file(self) -> Path:
        return self.path / "SKILL.md"

    def instructions(self) -> str:
        return split_front_matter(self.skill_file.read_text(encoding="utf-8"))[1].strip()

    def files(self) -> list[str]:
        out = []
        for p in sorted(self.path.rglob("*")):
            if p.is_file() and p.name != "SKILL.md" and not any(part.startswith(".") or part == "__pycache__"
                                                                for part in p.relative_to(self.path).parts):
                out.append(p.relative_to(self.path).as_posix())
        return out


@dataclass
class SkillRegistry:
    roots: list[tuple[Path, str]]  # (folder, source label), lowest priority first
    skills: dict[str, Skill] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    disabled: set[str] = field(default_factory=set)

    @classmethod
    def from_config(cls, cfg: dict) -> SkillRegistry:
        scfg = cfg.get("skills") or {}
        roots: list[tuple[Path, str]] = [(BUILTIN_DIR, "built-in")]
        for extra in scfg.get("paths") or []:
            roots.append((Path(str(extra)).expanduser(), str(extra)))
        roots.append((user_skills_dir(), "user"))
        reg = cls(roots, disabled={str(n) for n in scfg.get("disabled") or []})
        reg.refresh()
        return reg

    def refresh(self) -> None:
        self.skills, self.problems = {}, []
        for index, (root, source) in enumerate(self.roots):
            if not root.is_dir():
                continue
            for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
                if not (folder / "SKILL.md").is_file():
                    continue
                try:
                    skill = load_skill(folder, source, index)
                except SkillError as e:
                    self.problems.append(f"{folder}: {e}")
                    continue
                if skill.name not in self.disabled:
                    self.skills[skill.name] = skill

    def get(self, name: str) -> Skill | None:
        return self.skills.get(str(name).strip().lower())

    def prompt_section(self) -> str:
        if not self.skills:
            return ""
        lines, size = [], 0
        for s in sorted(self.skills.values(), key=lambda s: s.name):
            line = f"- {s.name}: {s.description}"
            if size + len(line) > MAX_PROMPT_CHARS:
                lines.append(f'- … and {len(self.skills) - len(lines)} more — call list_skills(query="...") to search all skills')
                break
            lines.append(line)
            size += len(line)
        return (
            "Skills: instructions for particular kinds of task. When a task matches a skill below, call use_skill "
            "with its name before you start, and follow what it says. Load only the skills you need.\n"
            + "\n".join(lines)
        )


class SkillError(Exception):
    pass


def user_skills_dir() -> Path:
    return hayula_home() / "skills"


def split_front_matter(text: str) -> tuple[dict, str]:
    text = text.lstrip("\ufeff")
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", text, re.DOTALL)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        raise SkillError(f"front matter is not valid YAML: {e}") from None
    if not isinstance(meta, dict):
        raise SkillError("front matter must be a mapping of keys to values")
    return meta, text[m.end():]


def load_skill(folder: Path, source: str = "user", root_index: int = 0) -> Skill:
    f = folder / "SKILL.md"
    if f.stat().st_size > MAX_SKILL_BYTES:
        raise SkillError(f"SKILL.md is larger than {MAX_SKILL_BYTES} bytes")
    try:
        text = f.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise SkillError("SKILL.md is not UTF-8 text") from None
    meta, body = split_front_matter(text)
    name = str(meta.get("name") or folder.name).strip().lower()
    if not NAME_RE.match(name):
        raise SkillError(f"name {name!r} must be lowercase letters, digits and dashes (at most 64)")
    description = " ".join(str(meta.get("description") or "").split())
    if not description:
        raise SkillError("front matter needs a description (what the skill is for and when to use it)")
    if len(description) > MAX_DESCRIPTION:
        description = description[: MAX_DESCRIPTION - 1] + "…"
    if not body.strip():
        raise SkillError("SKILL.md has no instructions after the front matter")
    return Skill(name=name, description=description, path=folder.resolve(), source=source, root_index=root_index)


def render_skill_file(name: str, description: str, instructions: str) -> str:
    meta = yaml.safe_dump({"name": name, "description": description}, allow_unicode=True, sort_keys=False).strip()
    return f"---\n{meta}\n---\n\n{instructions.strip()}\n"


def write_user_skill(name: str, description: str, instructions: str, files: dict[str, str] | None = None) -> Path:
    """Create or replace a skill in the user's folder. Validates everything before writing."""
    name = str(name).strip().lower()
    if not NAME_RE.match(name):
        raise SkillError(f"name {name!r} must be lowercase letters, digits and dashes (at most 64)")
    description = " ".join(str(description).split())
    if not description:
        raise SkillError("description is empty")
    if not str(instructions).strip():
        raise SkillError("instructions are empty")
    folder = user_skills_dir() / name
    extra: list[tuple[Path, str]] = []
    for rel, content in (files or {}).items():
        target = (folder / str(rel)).resolve()
        if folder.resolve() not in target.parents or target.name == "SKILL.md":
            raise SkillError(f"file {rel!r} must be a relative path inside the skill folder (not SKILL.md)")
        extra.append((target, str(content)))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(render_skill_file(name, description, str(instructions)), encoding="utf-8", newline="\n")
    for target, content in extra:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    load_skill(folder)  # make sure what we wrote loads
    return folder
