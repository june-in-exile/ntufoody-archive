#!/usr/bin/env python3
"""Download wp-content/uploads images that are still preserved in the Wayback Machine.

Strategy:
  1. Bulk-query the CDX API for everything Wayback has under ntufoody.tw/wp-content/uploads/
     (one HTTP call gives the full index).
  2. Intersect with the set of image references that have no local file yet.
  3. Download each intersecting image at its best-matching snapshot timestamp
     (closest to TARGET_TIMESTAMP, preferring earlier when equidistant).
  4. Validate the response is an actual image; skip Wayback's HTML 404 pages.

Safe to re-run: existing local files are not re-downloaded. Use --refresh-index
to force a fresh CDX pull (otherwise the cached .cdx_index.json is reused).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).parent
SITE = ROOT / "site"
INDEX_PATH = ROOT / ".cdx_index.json"

TARGET_TIMESTAMP = "20250104013512"  # user-specified reference snapshot
TARGET_INT = int(TARGET_TIMESTAMP)

WAYBACK_RAW = "https://web.archive.org/web/{ts}im_/https://ntufoody.tw{path}"
CDX_URL = "https://web.archive.org/cdx/search/cdx"
CDX_PARAMS = {
    "url": "ntufoody.tw/wp-content/uploads/",
    "matchType": "prefix",
    "filter": "statuscode:200",
    "output": "json",
    "fl": "timestamp,original",
    "from": "20150101",
    "to": "20260101",
}

BASE_DELAY = 0.6
RATE_LIMIT_SLEEP = 30.0
TIMEOUT = 45
MIN_IMAGE_BYTES = 200

IMAGE_MAGIC = (
    b"\xff\xd8\xff",
    b"\x89PNG\r\n\x1a\n",
    b"GIF87a",
    b"GIF89a",
    b"RIFF",
    b"BM",
)

URL_PAT = re.compile(
    r'(?:src|href|srcset|data-[a-z-]+)="[^"]*?(/wp-content/uploads/[^"\s,]+\.(?:jpe?g|png|gif|webp))',
    re.IGNORECASE,
)
WAYBACK_URL_PAT = re.compile(
    r'https?://web\.archive\.org/web/\d+(?:im_|id_)?/https?://ntufoody\.tw'
    r'(/wp-content/uploads/[^"\s,]+\.(?:jpe?g|png|gif|webp))',
    re.IGNORECASE,
)


def looks_like_image(blob: bytes) -> bool:
    return len(blob) >= MIN_IMAGE_BYTES and any(blob.startswith(sig) for sig in IMAGE_MAGIC)


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/png,image/jpeg,image/*,*/*;q=0.8",
    })
    return s


def collect_missing_images() -> set[str]:
    paths: set[str] = set()
    for html in SITE.rglob("*.html"):
        try:
            text = html.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        paths.update(URL_PAT.findall(text))
        paths.update(WAYBACK_URL_PAT.findall(text))
    return {urllib.parse.unquote(p) for p in paths if not (SITE / p.lstrip("/")).exists()}


def fetch_cdx_index(session: requests.Session) -> dict[str, str]:
    """Pull all wp-content/uploads/ entries from CDX. Returns {path: best_timestamp}."""
    r = session.get(CDX_URL, params=CDX_PARAMS, timeout=180)
    r.raise_for_status()
    data = json.loads(r.text)
    archived: dict[str, str] = {}
    for ts, original in data[1:]:
        path = urllib.parse.urlparse(original).path
        if not path:
            continue
        key = urllib.parse.unquote(path)
        cur = archived.get(key)
        if cur is None or abs(int(ts) - TARGET_INT) < abs(int(cur) - TARGET_INT):
            archived[key] = ts
    return archived


def load_or_build_index(session: requests.Session, refresh: bool) -> dict[str, str]:
    if not refresh and INDEX_PATH.exists():
        return json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    print("fetching CDX index...", flush=True)
    index = fetch_cdx_index(session)
    INDEX_PATH.write_text(json.dumps(index, sort_keys=True), encoding="utf-8")
    print(f"cached CDX index ({len(index)} entries) to {INDEX_PATH.name}", flush=True)
    return index


def fetch_one(session: requests.Session, path: str, timestamp: str) -> str:
    """Returns 'ok', 'miss', or 'rate_limited'."""
    target = SITE / path.lstrip("/")
    if target.exists():
        return "ok"
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = urllib.parse.quote(path, safe="/-_.~")
    url = WAYBACK_RAW.format(ts=timestamp, path=encoded)
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException:
        return "miss"
    if r.status_code == 429:
        return "rate_limited"
    if r.status_code == 200 and looks_like_image(r.content):
        target.write_bytes(r.content)
        return "ok"
    return "miss"


class Progress:
    def __init__(self, total: int):
        self.total = total
        self.lock = threading.Lock()
        self.done = 0
        self.ok = 0
        self.miss = 0
        self.rate_limited = 0
        self.start = time.time()

    def record(self, result: str) -> None:
        with self.lock:
            self.done += 1
            setattr(self, result, getattr(self, result) + 1)
            if self.done % 25 == 0 or self.done == self.total:
                elapsed = time.time() - self.start
                rate = self.done / elapsed if elapsed else 0
                eta = (self.total - self.done) / rate if rate else 0
                print(
                    f"[{self.done}/{self.total}] ok={self.ok} miss={self.miss} "
                    f"rl={self.rate_limited} rate={rate:.1f}/s eta={eta/60:.1f}m",
                    flush=True,
                )


def worker(session: requests.Session, path: str, timestamp: str, progress: Progress, pacer: threading.Event) -> None:
    for _ in range(3):
        pacer.wait()
        result = fetch_one(session, path, timestamp)
        if result != "rate_limited":
            progress.record(result)
            time.sleep(BASE_DELAY)
            return
        if pacer.is_set():
            pacer.clear()
            print(f"[rate-limit] pausing {RATE_LIMIT_SLEEP}s", flush=True)
            time.sleep(RATE_LIMIT_SLEEP)
            pacer.set()
    progress.record("rate_limited")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--refresh-index", action="store_true",
                        help="force a fresh CDX pull instead of using the cached index")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv[1:])

    session = make_session()
    index = load_or_build_index(session, args.refresh_index)
    missing = collect_missing_images()
    todo = sorted(p for p in missing if p in index)
    if args.limit > 0:
        todo = todo[: args.limit]

    print(
        f"missing locally: {len(missing)} | archived in Wayback: {len(index)} | "
        f"recoverable: {len(todo)} (workers={args.workers})",
        flush=True,
    )
    if not todo:
        return 0

    progress = Progress(len(todo))
    pacer = threading.Event()
    pacer.set()

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(worker, session, p, index[p], progress, pacer) for p in todo]
        for _ in as_completed(futures):
            pass

    print(
        f"done: ok={progress.ok} miss={progress.miss} rate_limited={progress.rate_limited} "
        f"of {progress.total}",
        flush=True,
    )
    print(f"\nunrecoverable references: {len(missing) - len(todo)} "
          f"(no Wayback snapshot exists — will fall back to Wayback URL in HTML)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
