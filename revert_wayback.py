#!/usr/bin/env python3
"""Revert Wayback image URLs back to root-relative /wp-content/uploads/... paths."""
from pathlib import Path
import re
import sys

SITE = Path(__file__).parent / "site"
WAYBACK_PAT = re.compile(r'https?://web\.archive\.org/web/\d+(?:im_|id_)?/https?://ntufoody\.tw(/wp-content/uploads/[^"\'\s,]+)')


def process(path: Path) -> bool:
    try:
        text = path.read_text(encoding='utf-8', errors='ignore')
    except Exception:
        return False
    new = WAYBACK_PAT.sub(r'\1', text)
    if new != text:
        path.write_text(new, encoding='utf-8')
        return True
    return False


def main() -> int:
    htmls = list(SITE.rglob('*.html'))
    changed = sum(1 for p in htmls if process(p))
    print(f"processed {len(htmls)} html files, reverted {changed}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
