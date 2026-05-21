#!/usr/bin/env python3
"""Map rescued local images to WordPress paths and symlink them into the backup site."""
from __future__ import annotations

import json
import re
from pathlib import Path

BACKUP = Path("/Users/june/Documents/ntufoody/site")
RESCUE_JSON = Path("/Users/june/Documents/ntufoody/rescue_out/posts_json")
LOCAL_IMG_DIRS = [
    Path("/Users/june/Documents/ntufoody/astro_content/images"),
    Path("/Users/june/Documents/ntufoody/rescue_out/images"),
    Path("/Users/june/Documents/ntufoody/site/public/images"),
]

IMG_TAG_RE = re.compile(r'<img\b[^>]*>', re.IGNORECASE)
SRC_RE = re.compile(r'\bsrc="images/([^"]+)"')
SRCSET_RE = re.compile(r'\b(?:srcset|data-srcset)="([^"]+)"')
DATA_SRC_RE = re.compile(r'\b(?:data-src|data-orig-file|data-large-file|data-medium-file)="(https?://ntufoody\.tw/wp-content/uploads/[^"]+)"')
PLAIN_WP_RE = re.compile(r'"(https?://ntufoody\.tw/wp-content/uploads/[^"]+\.(?:jpg|jpeg|png|gif|webp))"', re.IGNORECASE)


def find_local_dir() -> Path:
    for d in LOCAL_IMG_DIRS:
        if d.exists() and any(d.iterdir()):
            return d
    raise SystemExit("no local image directory with content found")


def wp_to_relative(url: str) -> str:
    """Extract the /wp-content/uploads/... portion."""
    idx = url.find("/wp-content/")
    return url[idx:] if idx >= 0 else url


def build_mapping() -> dict[str, str]:
    """wp-content/uploads path → local image filename, parsed from posts_json."""
    mapping: dict[str, str] = {}
    json_files = list(RESCUE_JSON.glob("*.json"))
    for jf in json_files:
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        body = data.get("body_html", "") or ""
        for tag in IMG_TAG_RE.findall(body):
            src_match = SRC_RE.search(tag)
            if not src_match:
                continue
            local_name = src_match.group(1)
            urls: list[str] = []
            ss = SRCSET_RE.search(tag)
            if ss:
                for piece in ss.group(1).split(","):
                    url = piece.strip().split()[0]
                    if "ntufoody.tw/wp-content/uploads/" in url:
                        urls.append(url)
            for m in DATA_SRC_RE.finditer(tag):
                urls.append(m.group(1))
            for url in urls:
                rel = wp_to_relative(url)
                if rel not in mapping:
                    mapping[rel] = local_name
    return mapping


def link_images(mapping: dict[str, str], local_dir: Path) -> tuple[int, int, int]:
    linked = 0
    skipped_exists = 0
    missing_local = 0
    for rel, local_name in mapping.items():
        target = BACKUP / rel.lstrip("/")
        if target.exists():
            skipped_exists += 1
            continue
        src = local_dir / local_name
        if not src.exists():
            missing_local += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.symlink_to(src.resolve())
            linked += 1
        except FileExistsError:
            skipped_exists += 1
    return linked, skipped_exists, missing_local


def main() -> int:
    local_dir = find_local_dir()
    print(f"using local image dir: {local_dir}")
    mapping = build_mapping()
    print(f"mapped {len(mapping)} wp-content URLs to local images")
    linked, skipped, missing = link_images(mapping, local_dir)
    print(f"linked: {linked}, already-present: {skipped}, mapped-but-local-file-missing: {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
