#!/usr/bin/env python3
"""Rewrite ntufoody.tw absolute URLs to root-relative paths in downloaded HTML."""
from pathlib import Path
import re
import sys

SITE = Path(__file__).parent / "site"

PATTERNS = [
    (re.compile(r'https?://ntufoody\.tw/'), '/'),
    (re.compile(r'(?<!:)//ntufoody\.tw/'), '/'),
    (re.compile(r'https?://ntufoody\.tw(?=["\'\s>])'), '/'),
]


def clean_file(path: Path) -> int:
    try:
        text = path.read_text(encoding='utf-8', errors='ignore')
    except Exception as e:
        print(f"skip {path}: {e}", file=sys.stderr)
        return 0
    original = text
    for pattern, repl in PATTERNS:
        text = pattern.sub(repl, text)
    if text != original:
        path.write_text(text, encoding='utf-8')
        return 1
    return 0


def main() -> int:
    if not SITE.exists():
        print(f"missing {SITE}", file=sys.stderr)
        return 1
    files = list(SITE.rglob('*.html'))
    changed = sum(clean_file(p) for p in files)
    print(f"processed {len(files)} html files, rewrote {changed}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
