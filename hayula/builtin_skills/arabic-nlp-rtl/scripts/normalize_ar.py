#!/usr/bin/env python3
"""Normalize Arabic text from stdin. Keep the original; this output is for processing."""
import argparse, re, sys, unicodedata

INVISIBLE = re.compile("[\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069\ufeff]")
MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06dc\u06df-\u06e4\u06e7\u06e8\u06ea-\u06ed]")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
SEARCH = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"})
LOOSE = str.maketrans({"ة": "ه", "ؤ": "و", "ئ": "ي"})

def normalize(text, level="search"):
    text = unicodedata.normalize("NFC" if level == "clean" else "NFKC", text)
    text = INVISIBLE.sub("", text).replace("\u0640", "")
    if level in ("search", "loose"):
        text = MARKS.sub("", text).translate(SEARCH).translate(DIGITS)
    if level == "loose":
        text = text.translate(LOOSE)
    return text

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--level", choices=["clean", "search", "loose"], default="search")
    a = p.parse_args()
    sys.stdin.reconfigure(encoding="utf-8"); sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        sys.stdout.write(normalize(line, a.level))
