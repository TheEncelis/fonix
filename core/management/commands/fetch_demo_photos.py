"""Download real, freely licensed smartphone photos for the demo data.

    python manage.py fetch_demo_photos            # fill data/demo_photos/ (skips models already cached)
    python manage.py fetch_demo_photos --refresh  # re-download everything

Photos come from Wikimedia Commons model categories. Only CC0 / public-domain /
CC BY / CC BY-SA files are kept; author and licence are stored in
data/demo_photos/manifest.json and shown on the /page/credits/ page.
Images are re-encoded (max 1000 px JPEG, metadata stripped) before being cached.
"""

import io
import json
import re
import time
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.html import strip_tags
from PIL import Image, ImageOps

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "FonixDemoSeeder/1.0 (educational marketplace demo; python-requests)"}
OUT = Path(settings.BASE_DIR) / "data" / "demo_photos"
PER_MODEL = 6
MAX_EDGE = 1000

# Catalog model full name -> Commons categories to try (first match with photos wins)
PHOTO_SOURCES = {
    "Apple iPhone 17 Pro Max": ["IPhone 17 Pro Max", "IPhone 17 Pro"],
    "Apple iPhone 17 Pro": ["IPhone 17 Pro"],
    "Apple iPhone Air": ["IPhone Air"],
    "Apple iPhone 16 Pro Max": ["IPhone 16 Pro Max", "IPhone 16 Pro"],
    "Apple iPhone 16 Pro": ["IPhone 16 Pro"],
    "Apple iPhone 16": ["IPhone 16"],
    "Apple iPhone 15 Pro Max": ["IPhone 15 Pro Max"],
    "Apple iPhone 15 Pro": ["IPhone 15 Pro"],
    "Apple iPhone 15": ["IPhone 15"],
    "Apple iPhone 14 Pro Max": ["IPhone 14 Pro Max", "IPhone 14 Pro"],
    "Apple iPhone 14 Pro": ["IPhone 14 Pro"],
    "Apple iPhone 14": ["IPhone 14"],
    "Apple iPhone 13 Pro Max": ["IPhone 13 Pro Max", "IPhone 13 Pro"],
    "Apple iPhone 13 Pro": ["IPhone 13 Pro"],
    "Apple iPhone 13": ["IPhone 13"],
    "Apple iPhone 12 Pro": ["IPhone 12 Pro"],
    "Apple iPhone 12": ["IPhone 12"],
    "Apple iPhone 11 Pro": ["IPhone 11 Pro"],
    "Apple iPhone 11": ["IPhone 11"],
    "Apple iPhone XR": ["IPhone XR"],
    "Samsung Galaxy S25 Ultra": ["Samsung Galaxy S25 Ultra"],
    "Samsung Galaxy S24 Ultra": ["Samsung Galaxy S24 Ultra"],
    "Samsung Galaxy S24": ["Samsung Galaxy S24"],
    "Samsung Galaxy S23 Ultra": ["Samsung Galaxy S23 Ultra"],
    "Samsung Galaxy S23": ["Samsung Galaxy S23"],
    "Samsung Galaxy A15": ["Samsung Galaxy A15"],
    "Xiaomi Xiaomi 14": ["Xiaomi 14"],
    "Xiaomi Xiaomi 14 Ultra": ["Xiaomi 14 Ultra"],
    "Xiaomi Xiaomi 13T": ["Xiaomi 13T"],
    "Redmi Note 13": ["Redmi Note 13"],
    "Redmi Note 12": ["Redmi Note 12"],
    "Redmi Note 14": ["Redmi Note 14"],
    "Google Pixel 9 Pro": ["Google Pixel 9 Pro"],
    "Google Pixel 9": ["Google Pixel 9"],
    "Google Pixel 8 Pro": ["Google Pixel 8 Pro"],
    "Google Pixel 8": ["Google Pixel 8"],
    "Google Pixel 7a": ["Google Pixel 7a"],
    "Huawei Pura 70": ["Huawei Pura 70"],
    "Huawei Mate 60 Pro": ["Huawei Mate 60 Pro"],
}

SKIP_TITLE = re.compile(r"logo|screenshot|screen shot|diagram|chart|icon|sample|taken with|keynote|event|presentation|"
                        r"teardown|ifixit|x-ray|benchmark|\.svg|\.gif|\.tif", re.I)
OK_LICENSE = re.compile(r"^(cc0|public domain|pd|cc by(-sa)? [0-9.]+)", re.I)


def model_slug(full_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", full_name.lower()).strip("-")


class Command(BaseCommand):
    help = "Download freely licensed smartphone photos from Wikimedia Commons for the demo seed."

    def add_arguments(self, parser):
        parser.add_argument("--refresh", action="store_true", help="Re-download every model from scratch")
        parser.add_argument("--top-up", type=int, default=0,
                            help="Fetch more photos for models that have fewer than N (keeps reviewed ones)")
        parser.add_argument("--only", default="", help="Comma-separated model full names")

    def api(self, **params):
        for attempt in range(5):
            try:
                r = requests.get(API, headers=UA, timeout=40, params={"action": "query", "format": "json", **params})
                return r.json()
            except (requests.RequestException, ValueError):
                time.sleep(3 * (attempt + 1))
        return {}

    def handle(self, *args, **opts):
        OUT.mkdir(parents=True, exist_ok=True)
        manifest_path = OUT / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        only = {s.strip() for s in opts["only"].split(",") if s.strip()}
        blocked = set(json.loads((OUT / "blocklist.json").read_text(encoding="utf-8"))) if (OUT / "blocklist.json").exists() else set()

        for full_name, categories in PHOTO_SOURCES.items():
            if only and full_name not in only:
                continue
            slug = model_slug(full_name)
            entries = [] if opts["refresh"] else list(manifest.get(full_name, []))
            if entries and not opts["refresh"] and (not opts["top_up"] or len(entries) >= opts["top_up"]):
                continue
            have = {e["title"] for e in entries}
            # normal run: PER_MODEL photos; top-up: PER_MODEL new candidates to review on top of kept ones
            limit = len(entries) + PER_MODEL
            for cat in categories:
                data = self.api(list="categorymembers", cmtitle=f"Category:{cat}", cmtype="file", cmlimit=100)
                titles = [m["title"] for m in data.get("query", {}).get("categorymembers", [])
                          if m["title"].lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                          and not SKIP_TITLE.search(m["title"]) and m["title"] not in blocked
                          and m["title"] not in have]
                if titles:
                    break
            if not titles:
                self.stdout.write(self.style.WARNING(f"  no photos: {full_name}"))
                continue
            (OUT / slug).mkdir(exist_ok=True)
            for chunk_start in range(0, len(titles), 40):
                if len(entries) >= limit:
                    break
                info = self.api(titles="|".join(titles[chunk_start:chunk_start + 40]), prop="imageinfo",
                                iiprop="url|size|extmetadata", iiurlwidth=MAX_EDGE,
                                iiextmetadatafilter="LicenseShortName|LicenseUrl|Artist")
                pages = sorted(info.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("title", ""))
                for page in pages:
                    if len(entries) >= limit:
                        break
                    ii = (page.get("imageinfo") or [{}])[0]
                    md = ii.get("extmetadata", {})
                    license_name = md.get("LicenseShortName", {}).get("value", "")
                    if not OK_LICENSE.match(license_name) or min(ii.get("width", 0), ii.get("height", 0)) < 600:
                        continue
                    try:
                        raw = requests.get(ii.get("thumburl") or ii["url"], headers=UA, timeout=60).content
                        img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
                        img.load()
                    except Exception:
                        continue
                    img = img.convert("RGB")
                    img.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                    used = {int(Path(e["file"]).stem) for e in entries if Path(e["file"]).stem.isdigit()}
                    name = f"{max(used | {0}) + 1:02d}.jpg"
                    img.save(OUT / slug / name, format="JPEG", quality=84, optimize=True)
                    entries.append({
                        "file": f"{slug}/{name}",
                        "title": page["title"],
                        "source": ii.get("descriptionurl", ""),
                        "author": strip_tags(md.get("Artist", {}).get("value", "")).strip()[:200] or "Unknown",
                        "license": license_name,
                        "license_url": md.get("LicenseUrl", {}).get("value", ""),
                    })
                    time.sleep(0.4)
            manifest[full_name] = entries
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            self.stdout.write(f"  {len(entries)} photos: {full_name}")
        self.stdout.write(self.style.SUCCESS(f"Done. {sum(len(v) for v in manifest.values())} photos cached in {OUT}"))
