#!/usr/bin/env python3
"""Smarter Wayback fetcher with connection reuse and adaptive backoff."""
from pathlib import Path
import re
import sys
import time
import urllib.parse

import requests

SITE = Path(__file__).parent / "site"
WAYBACK = "https://web.archive.org/web/20250520id_/https://ntufoody.tw{path}"
BASE_DELAY = 2.0
BACKOFF_DELAY = 60.0
MAX_RETRIES = 2
TIMEOUT = 30
SKIP_SUFFIXES = ('/feed', '/embed', '/trackback')

LINK_RE = re.compile(r'(?:href|src)="(/[^"#?]*)"')


def local_for(path: str) -> Path:
    if path.endswith('/') or '.' not in Path(path).name:
        return SITE / path.lstrip('/') / 'index.html'
    return SITE / path.lstrip('/')


def collect_missing(kind_filter: str | None) -> list[str]:
    seen: set[str] = set()
    missing: list[str] = []
    for html in SITE.rglob('*.html'):
        try:
            text = html.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        for path in LINK_RE.findall(text):
            if path in seen:
                continue
            seen.add(path)
            if any(path.endswith(s) for s in SKIP_SUFFIXES):
                continue
            if kind_filter and kind_filter not in path:
                continue
            if not local_for(path).exists():
                missing.append(path)
    return missing


def fetch(session: requests.Session, path: str) -> bool:
    target = local_for(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = urllib.parse.quote(path, safe='/-_.~')
    url = WAYBACK.format(path=encoded)
    for attempt in range(MAX_RETRIES + 1):
        try:
            r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
            if r.status_code == 200 and len(r.content) >= 200:
                target.write_bytes(r.content)
                return True
            if r.status_code in (404, 403):
                return False
            time.sleep(BACKOFF_DELAY)
        except requests.exceptions.RequestException:
            if attempt < MAX_RETRIES:
                time.sleep(BACKOFF_DELAY)
            else:
                return False
    return False


def main(argv: list[str]) -> int:
    kind_filter = argv[1] if len(argv) > 1 else None
    missing = collect_missing(kind_filter)
    print(f"missing: {len(missing)} paths (filter={kind_filter})")
    if not missing:
        return 0

    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,*/*;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
    })

    ok = 0
    consec_fail = 0
    for i, path in enumerate(missing, 1):
        if fetch(session, path):
            ok += 1
            consec_fail = 0
            print(f"[{i}/{len(missing)}] OK   {path}", flush=True)
        else:
            consec_fail += 1
            print(f"[{i}/{len(missing)}] miss {path}", flush=True)
            if consec_fail >= 5:
                print(f"   ...{consec_fail} consecutive fails, sleeping {BACKOFF_DELAY}s", flush=True)
                time.sleep(BACKOFF_DELAY)
                consec_fail = 0
        time.sleep(BASE_DELAY)

    print(f"done: {ok}/{len(missing)} fetched")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
