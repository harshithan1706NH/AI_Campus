"""Collect curated openly licensed photos from Wikimedia Commons Category listings.

Uses one batched generator=categorymembers call per category (minimizing API requests
to avoid HTTP 429) and respects Retry-After headers. Writes provenance metadata to
ml_service/candidate_manifest.csv after each category.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "SmartCampusMLDataset/1.0 (https://commons.wikimedia.org/; academic-project)"

BASE_DIR = Path(__file__).resolve().parent
EXISTING_IMG_DIR = BASE_DIR / "images"
OUT_DIR = BASE_DIR / "candidate_images"
MANIFEST_PATH = BASE_DIR / "candidate_manifest.csv"

FIELDNAMES = [
    "filename", "slug", "category_guess", "commons_category", "title",
    "source_url", "license", "author", "commons_description", "width", "height"
]

ALLOWED_LICENSE_RE = re.compile(
    r"^(cc0|cc[- ]by([- ][0-9.]+)?|cc[- ]by[- ]sa([- ][0-9.]+)?|public domain|pd[- ].*)$",
    re.IGNORECASE,
)

BAD_TITLE_RE = re.compile(
    r"(logo|icon|symbol|diagram|chart|map|flag|coat[_ ]of[_ ]arms|stamp|poster|"
    r"vector|clipart|drawing|cartoon|illustration|screenshot|patent|plaque|painting|"
    r"engraving|sketch|silhouette|blueprint|schematic|banner|infographic|geneva|nations)",
    re.IGNORECASE,
)

# Category -> (slug, [(commons_category, max_take), ...])
PLAN = {
    "Electrical": (
        "electrical",
        [
            ("Category:Improper_electrical_wiring", 18),
            ("Category:Burnt_fuses", 10),
            ("Category:Electrical_fires", 10),
            ("Category:Damaged_power_outlets", 10),
            ("Category:Damaged_electrical_equipment", 10),
            ("Category:Broken_streetlights", 8),
        ],
    ),
    "Network": (
        "network",
        [
            ("Category:Patch_panels_for_networking", 14),
            ("Category:Network_cables", 12),
            ("Category:Ethernet_cables", 10),
            ("Category:Tangled_cables", 14),
            ("Category:Equipment_racks", 10),
            ("Category:Wireless_routers", 8),
            ("Category:Telecommunication_cables", 8),
        ],
    ),
    "Water & Plumbing": (
        "water_plumbing",
        [
            ("Category:Pipe_bursts", 14),
            ("Category:Water_damage", 14),
            ("Category:Leaking", 12),
            ("Category:Storm_drains", 10),
            ("Category:Damaged_water_supply_in_Baracoa", 8),
        ],
    ),
    "Cleanliness": (
        "cleanliness",
        [
            ("Category:Overflowing_waste_containers", 14),
            ("Category:Illegal_dumping", 12),
            ("Category:Dirty_toilets", 12),
            ("Category:Litter", 12),
        ],
    ),
    "Infrastructure": (
        "infrastructure",
        [
            ("Category:Potholes", 10),
            ("Category:Damaged_sidewalks", 10),
            ("Category:Broken_windows", 10),
            ("Category:Damaged_stairs", 10),
            ("Category:Deformed_signs", 8),
            ("Category:Defaced_signs", 8),
        ],
    ),
    "Furniture & Equipment": (
        "furniture_equipment",
        [
            ("Category:Damaged_benches", 14),
            ("Category:Broken_furniture", 14),
            ("Category:Damaged_furniture", 14),
            ("Category:School_desks", 8),
            ("Category:Broken_computer_keyboards", 10),
            ("Category:Broken_monitors", 10),
            ("Category:Broken_laptops", 10),
        ],
    ),
    "Safety & Security": (
        "safety_security",
        [
            ("Category:Shattered_glass_on_the_ground", 10),
            ("Category:Broken_glass_bottles", 8),
            ("Category:Emergency_exits", 8),
            ("Category:Fire_extinguishers", 8),
            ("Category:Damaged_fences", 12),
            ("Category:Broken_fences", 12),
            ("Category:Wet_floor_signs", 10),
            ("Category:Street_dogs", 8),
            ("Category:Manholes_without_covers", 10),
            ("Category:Rusty_padlocks", 6),
        ],
    ),
}


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def ahash(im: Image.Image, size: int = 8) -> str:
    g = im.convert("L").resize((size, size), Image.Resampling.LANCZOS)
    px = list(g.get_flattened_data()) if hasattr(g, "get_flattened_data") else list(g.getdata())
    avg = sum(px) / len(px)
    return "".join("1" if p > avg else "0" for p in px)


def hamming(a: str, b: str) -> int:
    return sum(c1 != c2 for c1, c2 in zip(a, b))


def get_with_retry(url: str, timeout: int = 20, retries: int = 3) -> bytes:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code == 429:
                wait = int(exc.headers.get("Retry-After") or (4 * (attempt + 1)))
                wait = min(wait, 25)
                print(f"    [429] waiting {wait}s...", flush=True)
                time.sleep(wait)
                continue
            raise
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise last_err if last_err else RuntimeError("failed")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for p in OUT_DIR.glob("*/*.jpg"):
        p.unlink()

    seen_sha: set[str] = set()
    seen_ahash: list[str] = []
    seen_titles: set[str] = set()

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

    total = 0
    with open(MANIFEST_PATH, "w", newline="", encoding="utf-8") as mf:
        writer = csv.DictWriter(mf, fieldnames=FIELDNAMES)
        writer.writeheader()
        mf.flush()

        for category, (slug, commons_cats) in PLAN.items():
            cat_dir = OUT_DIR / slug
            cat_dir.mkdir(parents=True, exist_ok=True)
            seq = 0
            print(f"\n=== {category} ===", flush=True)

            for ccat, max_take in commons_cats:
                params = {
                    "action": "query",
                    "generator": "categorymembers",
                    "gcmtitle": ccat,
                    "gcmtype": "file",
                    "gcmlimit": str(min(max_take * 2, 40)),
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata",
                    "iiurlwidth": "640",
                    "format": "json",
                }
                url = API_URL + "?" + urllib.parse.urlencode(params)
                try:
                    raw = get_with_retry(url, timeout=20, retries=3)
                    data = json.loads(raw.decode("utf-8"))
                except Exception as exc:
                    print(f"  [WARN] {ccat}: {exc}", flush=True)
                    time.sleep(2)
                    continue

                pages = list(data.get("query", {}).get("pages", {}).values())
                taken = 0
                for pg in pages:
                    if taken >= max_take:
                        break
                    title = pg.get("title", "")
                    if not title or title in seen_titles or BAD_TITLE_RE.search(title):
                        continue
                    infos = pg.get("imageinfo") or []
                    if not infos:
                        continue
                    info = infos[0]
                    if info.get("mime") not in ("image/jpeg", "image/png"):
                        continue
                    w, h = info.get("width", 0), info.get("height", 0)
                    if w < 360 or h < 260:
                        continue
                    if max(w / max(h, 1), h / max(w, 1)) > 2.4:
                        continue
                    meta = info.get("extmetadata") or {}
                    lic = strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
                    if not lic or not ALLOWED_LICENSE_RE.match(lic):
                        continue

                    dl_url = info.get("thumburl") or info.get("url")
                    if not dl_url:
                        continue

                    try:
                        img_raw = get_with_retry(dl_url, timeout=15, retries=2)
                        if len(img_raw) < 5000:
                            continue
                        with Image.open(io.BytesIO(img_raw)) as im:
                            rgb = im.convert("RGB")
                            ah = ahash(rgb)
                            if any(hamming(ah, prev) <= 6 for prev in seen_ahash):
                                continue
                            rgb.thumbnail((800, 800), Image.Resampling.LANCZOS)
                            buf = io.BytesIO()
                            rgb.save(buf, format="JPEG", quality=86)
                            jpeg_bytes = buf.getvalue()
                            fw, fh = rgb.size
                    except Exception:
                        continue

                    sha = hashlib.sha256(jpeg_bytes).hexdigest()
                    if sha in seen_sha:
                        continue

                    seq += 1
                    total += 1
                    taken += 1
                    fname = f"wc_{slug}_{seq:03d}.jpg"
                    (cat_dir / fname).write_bytes(jpeg_bytes)

                    seen_titles.add(title)
                    seen_sha.add(sha)
                    seen_ahash.append(ah)

                    desc = strip_html((meta.get("ImageDescription") or {}).get("value", ""))[:220]
                    author = strip_html((meta.get("Artist") or {}).get("value", ""))[:120]
                    writer.writerow({
                        "filename": fname,
                        "slug": slug,
                        "category_guess": category,
                        "commons_category": ccat,
                        "title": title[:160],
                        "source_url": info.get("descriptionurl") or dl_url,
                        "license": lic,
                        "author": author,
                        "commons_description": desc,
                        "width": fw,
                        "height": fh,
                    })
                    time.sleep(0.35)

                mf.flush()
                print(f"  {ccat}: +{taken} (cat total {seq})", flush=True)
                time.sleep(0.8)

    print(f"\nDone! Total candidate images downloaded: {total}", flush=True)


if __name__ == "__main__":
    main()
