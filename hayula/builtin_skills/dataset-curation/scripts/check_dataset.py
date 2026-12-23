#!/usr/bin/env python3
"""Check chat JSONL files for bad rows, duplicates, and overlap between splits."""
import hashlib, json, re, sys, unicodedata

ROLES = {"system", "user", "assistant", "tool"}

def key(messages):
    text = "\n".join(f"{m['role']}:{m.get('content') or ''}" for m in messages if m["role"] != "system")
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip().lower()
    return hashlib.sha256(text.encode()).hexdigest()

def problem(row):
    msgs = row.get("messages") if isinstance(row, dict) else None
    if not isinstance(msgs, list) or not msgs:
        return "no messages list"
    for m in msgs:
        if not isinstance(m, dict) or m.get("role") not in ROLES:
            return "bad role"
        content = m.get("content")
        if content is not None and not isinstance(content, str):
            return "content is not text"
        if m["role"] in ("user", "assistant") and not (content or "").strip() and not m.get("tool_calls"):
            return f"empty {m['role']} message"
    if msgs[-1]["role"] != "assistant":
        return "does not end with assistant"
    return None

def check(path):
    seen, bad, dups, rows = {}, [], 0, 0
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            rows += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                bad.append((n, "invalid JSON")); continue
            why = problem(row)
            if why:
                bad.append((n, why)); continue
            k = key(row["messages"])
            dups += k in seen
            seen.setdefault(k, n)
    print(f"{path}: {rows} rows, {len(bad)} bad, {dups} duplicates")
    for n, why in bad[:10]:
        print(f"  line {n}: {why}")
    return seen, bool(bad or dups)

def main():
    if len(sys.argv) < 2:
        sys.exit("usage: check_dataset.py FILE.jsonl [FILE.jsonl ...]")
    files = [(p, *check(p)) for p in sys.argv[1:]]
    failed = any(f[2] for f in files)
    for i, (a, ka, _) in enumerate(files):
        for b, kb, _ in files[i + 1:]:
            both = ka.keys() & kb.keys()
            if both:
                failed = True
                print(f"LEAK: {len(both)} rows shared by {a} and {b}")
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
