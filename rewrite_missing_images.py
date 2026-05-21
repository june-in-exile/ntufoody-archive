#!/usr/bin/env python3
"""Rewrite <img src> references for images we don't have locally to point at Wayback."""
from pathlib import Path
import re
import sys

SITE = Path(__file__).parent / "site"
WAYBACK_PREFIX = "https://web.archive.org/web/20250104013512im_/https://ntufoody.tw"

IMG_PATH_RE = re.compile(r'/wp-content/uploads/[^\s"\'<>]+')
SRCSET_ATTR_RE = re.compile(r'(srcset|data-srcset)="([^"]+)"', re.IGNORECASE)


def local_path(img: str) -> Path:
    return SITE / img.lstrip('/')


def rewrite_path(img: str) -> str:
    return WAYBACK_PREFIX + img if not local_path(img).exists() else img


def rewrite_srcset(match: re.Match) -> str:
    attr, value = match.group(1), match.group(2)
    parts = []
    for item in value.split(','):
        item = item.strip()
        if not item:
            continue
        bits = item.split(maxsplit=1)
        url = bits[0]
        rest = ' ' + bits[1] if len(bits) > 1 else ''
        if url.startswith('/wp-content/uploads/'):
            url = rewrite_path(url)
        parts.append(url + rest)
    return f'{attr}="{", ".join(parts)}"'


def rewrite_simple(match: re.Match) -> str:
    img = match.group(1)
    # Multi-value attrs (srcset, sizes, etc.) contain whitespace/commas inside the quotes.
    # The srcset handler runs first and already processed them; skip to avoid mangling.
    if ' ' in img or ',' in img:
        return match.group(0)
    return f'"{rewrite_path(img)}"'


def process(path: Path) -> bool:
    try:
        text = path.read_text(encoding='utf-8', errors='ignore')
    except Exception:
        return False
    original = text
    text = SRCSET_ATTR_RE.sub(rewrite_srcset, text)
    text = re.sub(r'"(/wp-content/uploads/[^"]+)"', rewrite_simple, text)
    if text != original:
        path.write_text(text, encoding='utf-8')
        return True
    return False


def main() -> int:
    htmls = list(SITE.rglob('*.html'))
    changed = sum(1 for p in htmls if process(p))
    print(f"processed {len(htmls)} html files, rewrote {changed}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
