"""Collect openly licensed real-world campus-issue photos from Wikimedia Commons.

Saves downloaded candidates into ml_service/candidate_images/<slug>/ and writes
provenance metadata to ml_service/candidate_manifest.csv so every image can be
visually verified before merging into ml_service/images/ and dataset.csv.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image

API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "SmartCampusIssueDataset/1.0 (academic campus ML project; non-commercial)"

BASE_DIR = Path(__file__).resolve().parent
EXISTING_IMG_DIR = BASE_DIR / "images"
OUT_DIR = BASE_DIR / "candidate_images"
MANIFEST_PATH = BASE_DIR / "candidate_manifest.csv"

ALLOWED_LICENSE_RE = re.compile(
    r"^(cc0|cc[- ]by([- ][0-9.]+)?|cc[- ]by[- ]sa([- ][0-9.]+)?|public domain|pd[- ].*)$",
    re.IGNORECASE,
)

# Avoid diagrams, icons, logos, maps, drawings, scans, historical engravings
BAD_TITLE_RE = re.compile(
    r"(logo|icon|symbol|diagram|chart|map|flag|coat[_ ]of[_ ]arms|stamp|poster|"
    r"vector|clipart|drawing|cartoon|illustration|screenshot|patent|plaque|painting|"
    r"engraving|sketch|silhouette|blueprint|schematic|banner|infographic|pdf|svg)",
    re.IGNORECASE,
)

# Category -> (slug, target_candidates, search_queries)
PLAN = {
    "Electrical": (
        "electrical",
        38,
        [
            "broken electrical outlet wall",
            "damaged electrical socket",
            "exposed electrical wires wall",
            "tangled electrical wiring mess",
            "burnt electrical outlet",
            "damaged power strip cord",
            "broken light switch wall",
            "broken street light fixture",
            "flickering broken fluorescent lamp",
            "electrical panel open wires",
            "dangling wires ceiling",
            "damaged extension cord plug",
        ],
    ),
    "Network": (
        "network",
        50,
        [
            "messy server rack cables",
            "tangled ethernet cables switch",
            "network switch patch panel cables",
            "damaged ethernet cable rj45",
            "unplugged ethernet cables",
            "wifi router blinking lights",
            "ceiling wifi access point",
            "broken fiber optic cable",
            "open telecom junction box wires",
            "messy telecom cables pole",
            "broken network wall jack",
            "data center cable mess",
            "cisco router cables rack",
            "patch panel tangled wires",
        ],
    ),
    "Water & Plumbing": (
        "water_plumbing",
        32,
        [
            "water pipe leak dripping",
            "burst water pipe street",
            "leaking faucet sink tap",
            "rusty leaking pipe",
            "clogged storm drain water",
            "blocked street drain trash",
            "water damage ceiling stain",
            "damp moldy wall water leak",
            "overflowing water tank",
            "flooded corridor floor water",
            "broken sink drain pipe",
        ],
    ),
    "Cleanliness": (
        "cleanliness",
        32,
        [
            "overflowing trash bin garbage",
            "litter floor hallway trash",
            "garbage pile dumped outdoors",
            "dirty public restroom toilet",
            "scattered food waste trash",
            "littered classroom floor",
            "overflowing dumpster rubbish",
            "plastic bottles litter grass",
            "graffiti vandalized wall",
            "moss algae dirty walkway",
        ],
    ),
    "Infrastructure": (
        "infrastructure",
        28,
        [
            "pothole asphalt road",
            "cracked concrete sidewalk",
            "crack plaster wall building",
            "peeling paint ceiling damage",
            "broken stairs steps damaged",
            "broken glass window shattered",
            "broken handrail railing stairs",
            "damaged road sign bent",
            "spalling concrete building wall",
        ],
    ),
    "Furniture & Equipment": (
        "furniture_equipment",
        36,
        [
            "broken wooden chair",
            "broken plastic chair",
            "broken park bench wood",
            "damaged school desk",
            "broken computer monitor screen",
            "broken laptop screen cracked",
            "broken keyboard keys missing",
            "damaged wooden door hinge",
            "broken whiteboard classroom",
            "old broken office chair",
            "broken cabinet drawer wood",
            "damaged printer machine",
        ],
    ),
    "Safety & Security": (
        "safety_security",
        40,
        [
            "open manhole cover missing",
            "broken fence hole chain link",
            "damaged metal gate",
            "blocked emergency exit door",
            "expired fire extinguisher",
            "missing fire extinguisher cabinet",
            "broken padlock door lock",
            "dark alley street light night",
            "wet floor caution sign",
            "sharp barbed wire fence damage",
            "broken glass shards ground",
            "warning sign hazard tape construction",
            "stray dog street resting",
            "snake grass outdoors",
        ],
    ),
}


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def ahash(im: Image.Image, size: int = 8) -> str:
    g = im.convert("L").resize((size, size), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    avg = sum(px) / len(px)
    return "".join("1" if p > avg else "0" for p in px)


def hamming(a: str, b: str) -> int:
    return sum(c1 != c2 for c1, c2 in zip(a, b))


def fetch_json(params: dict) -> dict:
    url = API_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seen_sha: set[str] = set()
    seen_ahash: list[str] = []
    seen_titles: set[str] = set()

    # Load hashes of existing images to avoid duplicates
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
    print(f"Loaded {len(seen_ahash)} existing image hashes.")

    manifest_rows: list[dict] = []
    if MANIFEST_PATH.exists():
        manifest_rows = list(csv.DictReader(open(MANIFEST_PATH, encoding="utf-8")))
        for r in manifest_rows:
            seen_titles.add(r["title"])
            p = OUT_DIR / r["slug"] / r["filename"]
            if p.exists():
                data = p.read_bytes()
                seen_sha.add(hashlib.sha256(data).hexdigest())
                try:
                    with Image.open(io.BytesIO(data)) as im:
                        seen_ahash.append(ahash(im))
                except Exception:
                    pass

    for category, (slug, target, queries) in PLAN.items():
        cat_dir = OUT_DIR / slug
        cat_dir.mkdir(parents=True, exist_ok=True)
        existing_count = sum(1 for r in manifest_rows if r["category_guess"] == category)
        seq = existing_count
        print(f"\n=== {category} (have {existing_count}, target {target}) ===")

        for q in queries:
            if existing_count >= target:
                break
            try:
                data = fetch_json({
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": "6",
                    "gsrlimit": "12",
                    "gsrsearch": q,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata",
                    "iiurlwidth": "1024",
                    "format": "json",
                })
            except Exception as exc:
                print(f"  [WARN] search failed for '{q}': {exc}")
                time.sleep(1.0)
                continue

            pages = list(data.get("query", {}).get("pages", {}).values())
            for pg in pages:
                if existing_count >= target:
                    break
                title = pg.get("title", "")
                if title in seen_titles or BAD_TITLE_RE.search(title):
                    continue
                infos = pg.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = info.get("mime", "")
                if mime not in ("image/jpeg", "image/png"):
                    continue
                w = info.get("width", 0)
                h = info.get("height", 0)
                if w < 400 or h < 300:
                    continue
                # Avoid extreme banners/panoramas
                ratio = max(w / max(h, 1), h / max(w, 1))
                if ratio > 2.6:
                    continue

                meta = info.get("extmetadata") or {}
                lic = strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
                if not lic or not ALLOWED_LICENSE_RE.match(lic.strip()):
                    continue

                dl_url = info.get("thumburl") or info.get("url")
                if not dl_url:
                    continue

                try:
                    raw = download_bytes(dl_url)
                    if len(raw) < 8000:
                        continue
                    with Image.open(io.BytesIO(raw)) as im:
                        rgb = im.convert("RGB")
                        ah = ahash(rgb)
                        if any(hamming(ah, prev) <= 6 for prev in seen_ahash):
                            continue
                        rgb.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
                        buf = io.BytesIO()
                        rgb.save(buf, format="JPEG", quality=88)
                        jpeg_bytes = buf.getvalue()
                        fw, fh = rgb.size
                except Exception as exc:
                    print(f"  [WARN] download failed for {title}: {exc}")
                    continue

                sha = hashlib.sha256(jpeg_bytes).hexdigest()
                if sha in seen_sha:
                    continue

                seq += 1
                fname = f"wm_{slug}_{seq:03d}.jpg"
                (cat_dir / fname).write_bytes(jpeg_bytes)

                seen_sha.add(sha)
                seen_ahash.append(ah)
                seen_titles.add(title)
                existing_count += 1

                desc = strip_html((meta.get("ImageDescription") or {}).get("value", ""))
                desc = re.sub(r"\s+", " ", desc)[:240]
                author = strip_html((meta.get("Artist") or {}).get("value", ""))
                author = re.sub(r"\s+", " ", author)[:120]
                src_page = info.get("descriptionurl") or dl_url

                manifest_rows.append({
                    "filename": fname,
                    "slug": slug,
                    "category_guess": category,
                    "query": q,
                    "title": title,
                    "source_url": src_page,
                    "license": lic,
                    "author": author,
                    "commons_description": desc,
                    "width": fw,
                    "height": fh,
                })
                print(f"  + {fname} [{lic}] ({fw}x{fh}) {title[:60]}")
                time.sleep(0.25)

            time.sleep(0.4)

    with open(MANIFEST_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[
            "filename", "slug", "category_guess", "query", "title",
            "source_url", "license", "author", "commons_description", "width", "height"
        ])
        w.writeheader()
        w.writerows(manifest_rows)

    print(f"\nDone! Total candidate images downloaded: {len(manifest_rows)}")


if __name__ == "__main__":
    main()
