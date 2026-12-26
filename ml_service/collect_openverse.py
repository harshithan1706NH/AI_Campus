"""Fast parallel collector for CC-licensed campus-issue photos via Openverse API.

Saves candidate JPEGs under ml_service/candidate_images/<slug>/ and appends
provenance metadata to ml_service/candidate_manifest.csv after each category.
"""

from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

API_URL = "https://api.openverse.org/v1/images/"
USER_AGENT = "SmartCampusIssueDataset/1.0 (academic research project)"

BASE_DIR = Path(__file__).resolve().parent
EXISTING_IMG_DIR = BASE_DIR / "images"
OUT_DIR = BASE_DIR / "candidate_images"
MANIFEST_PATH = BASE_DIR / "candidate_manifest.csv"

FIELDNAMES = [
    "filename", "slug", "category_guess", "query", "openverse_id",
    "source", "title", "source_url", "license", "author", "width", "height"
]

BAD_TITLE_RE = re.compile(
    r"(logo|icon|symbol|diagram|chart|map|flag|poster|vector|clipart|drawing|"
    r"cartoon|illustration|screenshot|meme|infographic|flyer|brochure|toy|lego|"
    r"miniature|doll|statue|sculpture|painting|sketch|wedding|selfie|portrait|"
    r"concert|fashion|cat\b|kitten|puppy\b|food truck|restaurant menu)",
    re.IGNORECASE,
)

# Category -> (slug, target_candidates, [(query, max_take), ...])
PLAN = {
    "Electrical": (
        "electrical",
        36,
        [
            ("broken electrical outlet socket", 10),
            ("exposed electrical wires wall", 10),
            ("burned electrical outlet", 8),
            ("tangled power strip cords", 8),
            ("damaged light switch wall", 8),
            ("open electrical breaker panel", 8),
        ],
    ),
    "Network": (
        "network",
        46,
        [
            ("messy server rack cables", 14),
            ("tangled ethernet cables switch", 12),
            ("network patch panel cables", 12),
            ("open telecom box wires", 10),
            ("wifi router access point", 8),
            ("messy utility cables pole", 10),
        ],
    ),
    "Water & Plumbing": (
        "water_plumbing",
        32,
        [
            ("leaking faucet dripping tap", 8),
            ("water pipe leak dripping", 10),
            ("burst water pipe flooding", 8),
            ("clogged storm drain water", 10),
            ("water damage ceiling stain", 8),
            ("moldy damp wall leak", 8),
        ],
    ),
    "Cleanliness": (
        "cleanliness",
        32,
        [
            ("overflowing trash can bin", 10),
            ("garbage pile dumped street", 10),
            ("litter hallway floor trash", 8),
            ("dirty public toilet restroom", 10),
            ("scattered trash park grass", 8),
            ("overflowing dumpster rubbish", 8),
        ],
    ),
    "Infrastructure": (
        "infrastructure",
        28,
        [
            ("pothole asphalt road street", 8),
            ("cracked concrete sidewalk", 8),
            ("cracked wall plaster building", 8),
            ("broken window shattered glass", 8),
            ("damaged concrete stairs steps", 8),
            ("bent damaged road sign", 6),
        ],
    ),
    "Furniture & Equipment": (
        "furniture_equipment",
        36,
        [
            ("broken wooden chair", 10),
            ("broken plastic chair", 8),
            ("broken park bench damaged", 8),
            ("cracked broken laptop screen", 10),
            ("broken computer monitor screen", 8),
            ("broken keyboard missing keys", 8),
            ("damaged wooden cabinet drawer", 8),
        ],
    ),
    "Safety & Security": (
        "safety_security",
        40,
        [
            ("open manhole cover missing", 10),
            ("broken chain link fence hole", 10),
            ("wet floor caution sign", 8),
            ("blocked emergency exit door", 8),
            ("fire extinguisher wall", 6),
            ("dark alley street light night", 8),
            ("broken padlock gate lock", 8),
            ("warning hazard caution tape", 8),
            ("stray dog street", 6),
        ],
    ),
}

lock = threading.Lock()


def ahash(im: Image.Image, size: int = 8) -> str:
    g = im.convert("L").resize((size, size), Image.Resampling.LANCZOS)
    px = list(g.get_flattened_data()) if hasattr(g, "get_flattened_data") else list(g.getdata())
    avg = sum(px) / len(px)
    return "".join("1" if p > avg else "0" for p in px)


def hamming(a: str, b: str) -> int:
    return sum(c1 != c2 for c1, c2 in zip(a, b))


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_and_convert(item: dict) -> tuple[dict, bytes, int, int, str] | None:
    dl_url = item.get("url") or ""
    if not dl_url or dl_url.lower().endswith((".svg", ".gif", ".tif", ".tiff")):
        return None
    # Prefer direct URL first (fast on Flickr CDN), skip slow Openverse thumbnail proxy
    thumb = item.get("thumbnail") or ""
    # Skip openverse proxy thumbnails unless direct fails
    urls = [dl_url]
    if thumb and "api.openverse.org" not in thumb:
        urls.insert(0, thumb)

    for u in urls:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=7) as resp:
                raw = resp.read()
            if len(raw) < 6000 or len(raw) > 12_000_000:
                continue
            with Image.open(io.BytesIO(raw)) as im:
                rgb = im.convert("RGB")
                if rgb.width < 320 or rgb.height < 240:
                    return None
                if max(rgb.width / rgb.height, rgb.height / rgb.width) > 2.4:
                    return None
                ah = ahash(rgb)
                rgb.thumbnail((800, 800), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=86)
                return item, buf.getvalue(), rgb.width, rgb.height, ah
        except Exception:
            continue
    return None


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seen_sha: set[str] = set()
    seen_ahash: list[str] = []
    seen_ids: set[str] = set()

    if EXISTING_IMG_DIR.exists():
        for p in EXISTING_IMG_DIR.iterdir():
            if p.is_file():
                try:
                    data = p.read_bytes()
                    seen_sha.add(hashlib.sha256(data).hexdigest())
                    with Image.open(io.BytesIO(data)) as im:
                        seen_ahash.append(ahash(im))
                except Exception:
                    pass
    print(f"Loaded {len(seen_ahash)} existing image hashes.", flush=True)

    # Clear old partial files without manifest
    for p in OUT_DIR.glob("*/*.jpg"):
        p.unlink()
    if MANIFEST_PATH.exists():
        MANIFEST_PATH.unlink()

    manifest_rows: list[dict] = []

    with open(MANIFEST_PATH, "w", newline="", encoding="utf-8") as mf:
        writer = csv.DictWriter(mf, fieldnames=FIELDNAMES)
        writer.writeheader()
        mf.flush()

        for category, (slug, target, queries) in PLAN.items():
            cat_dir = OUT_DIR / slug
            cat_dir.mkdir(parents=True, exist_ok=True)
            have = 0
            seq = 0
            print(f"\n=== {category} (target {target}) ===", flush=True)

            for q, max_take in queries:
                if have >= target:
                    break
                params = {
                    "q": q,
                    "page_size": "20",
                    "license": "cc0,pdm,by,by-sa",
                    "extension": "jpg,png",
                    "mature": "false",
                    "source": "flickr,wordpress",
                }
                url = API_URL + "?" + urllib.parse.urlencode(params)
                try:
                    data = fetch_json(url)
                except urllib.error.HTTPError as exc:
                    print(f"  [WARN] HTTP {exc.code} for '{q}'", flush=True)
                    if exc.code == 429:
                        time.sleep(8)
                    continue
                except Exception as exc:
                    print(f"  [WARN] search failed for '{q}': {exc}", flush=True)
                    continue

                candidates = []
                for item in data.get("results") or []:
                    oid = item.get("id", "")
                    if not oid or oid in seen_ids:
                        continue
                    title = (item.get("title") or "").strip()
                    if BAD_TITLE_RE.search(title):
                        continue
                    w = item.get("width") or 0
                    h = item.get("height") or 0
                    if (w and w < 360) or (h and h < 260):
                        continue
                    if w and h and max(w / h, h / w) > 2.4:
                        continue
                    candidates.append(item)

                # Download candidates in parallel
                taken = 0
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
                    for res in ex.map(download_and_convert, candidates[: max_take * 2]):
                        if res is None or have >= target or taken >= max_take:
                            continue
                        item, jpeg_bytes, fw, fh, ah = res
                        sha = hashlib.sha256(jpeg_bytes).hexdigest()
                        with lock:
                            if sha in seen_sha:
                                continue
                            if any(hamming(ah, prev) <= 6 for prev in seen_ahash):
                                continue
                            seq += 1
                            fname = f"ov_{slug}_{seq:03d}.jpg"
                            (cat_dir / fname).write_bytes(jpeg_bytes)
                            seen_ids.add(item["id"])
                            seen_sha.add(sha)
                            seen_ahash.append(ah)
                            have += 1
                            taken += 1

                            lic = item.get("license") or ""
                            lic_ver = item.get("license_version") or ""
                            lic_str = (
                                f"CC {lic.upper()} {lic_ver}".strip()
                                if lic not in ("cc0", "pdm")
                                else lic.upper()
                            )
                            author = re.sub(r"\s+", " ", (item.get("creator") or "")).strip()[:120]
                            title = re.sub(r"\s+", " ", (item.get("title") or "")).strip()[:160]
                            row = {
                                "filename": fname,
                                "slug": slug,
                                "category_guess": category,
                                "query": q,
                                "openverse_id": item["id"],
                                "source": item.get("source") or "",
                                "title": title,
                                "source_url": item.get("foreign_landing_url") or item.get("url") or "",
                                "license": lic_str,
                                "author": author,
                                "width": fw,
                                "height": fh,
                            }
                            manifest_rows.append(row)
                            writer.writerow(row)
                mf.flush()
                print(f"  query '{q}' -> +{taken} (cat total {have}/{target})", flush=True)
                time.sleep(0.25)

    print(f"\nDone! Total candidate images downloaded: {len(manifest_rows)}", flush=True)


if __name__ == "__main__":
    main()
