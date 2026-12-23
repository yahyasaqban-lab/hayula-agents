#!/usr/bin/env python3
"""Index a folder of skills and warn about front matter problems and overlaps."""
import argparse, itertools, re, sys
from pathlib import Path

STOP = set("a an and any are as at be by for from in into is it its not of on or that the their this to use used using when with you your".split())

def front_matter(path):
    text = path.read_text(encoding="utf-8-sig")
    m = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return None
    try:
        import yaml
        try:
            data = yaml.safe_load(m[1])
        except yaml.YAMLError:
            return None
        return data if isinstance(data, dict) else None
    except ImportError:  # simple one-line fields only
        pairs = (l.split(":", 1) for l in m[1].splitlines() if re.match(r"[\w-]+:", l))
        return {k.strip(): v.strip().strip("\"'") for k, v in pairs}

def words(text):
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2 and w not in STOP}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--similarity", type=float, default=0.25)
    a = p.parse_args()
    skills, warnings = {}, []
    for f in sorted(a.root.glob("*/SKILL.md")):
        meta = front_matter(f)
        folder = f.parent.name
        if meta is None:
            warnings.append(f"{folder}: missing or invalid front matter"); continue
        name, desc = str(meta.get("name") or ""), " ".join(str(meta.get("description") or "").split())
        if name != folder:
            warnings.append(f"{folder}: name is '{name}'")
        if not desc:
            warnings.append(f"{folder}: no description")
        if len(desc) > 1024:
            warnings.append(f"{folder}: description is {len(desc)} characters")
        skills[folder] = desc
    for (n1, d1), (n2, d2) in itertools.combinations(skills.items(), 2):
        w1, w2 = words(d1), words(d2)
        score = len(w1 & w2) / len(w1 | w2) if w1 | w2 else 0
        if score >= a.similarity:
            warnings.append(f"similar ({score:.2f}): {n1} / {n2}")
    index = "# Skill index\n\n" + "".join(f"- `{n}`: {d}\n" for n, d in skills.items())
    if a.out:
        a.out.write_text(index, encoding="utf-8")
    else:
        print(index)
    for w in warnings:
        print("WARN", w, file=sys.stderr)
    print(f"{len(skills)} skills, {len(warnings)} warnings", file=sys.stderr)

if __name__ == "__main__":
    main()
