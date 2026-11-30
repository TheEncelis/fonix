"""Populate Fonix with realistic demo data.

    python manage.py fetch_demo_photos     # once: download real phone photos (Wikimedia Commons)
    python manage.py seed_data             # regions, catalog + logos, people, stores, listings
    python manage.py seed_data --reset     # delete every non-staff account first, then seed
    python manage.py seed_data --catalog-only

People and stores are fictional (see core/demo_data.py). Photos are real, freely
licensed Wikimedia Commons images; their authors are listed on /page/credits/.
"""

import io
import json
import random
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from accounts.models import StoreProfile, StoreVerificationRequest
from catalog.models import Brand, District, PhoneModel, Region
from catalog.text import catalog_slug
from core.demo_data import (NEW_TEXT, PHOTO_SIBLINGS, POPULARITY, PRICE_TABLE, PRIVATE_SELLERS, REJECTED_SAMPLES, STORE_STOCK,
                            STORE_TEXT_NEW, STORE_TEXT_USED, STORES, USD_UZS, USED_STORES, USED_TEXT)
from core.images import process_image
from listings.models import COLOR_HEX, Listing, ListingImage
from wallet.services import adjust_balance, purchase_promotion

User = get_user_model()
DATA_DIR = Path(settings.BASE_DIR) / "data"
DEMO_PASSWORD = "fonix12345"

LATIN_EN = str.maketrans({"‘": "", "’": "", "ʻ": "", "'": ""})


def _font(size, bold=True):
    candidates = ["arialbd.ttf" if bold else "arial.ttf", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
                  "C:/Windows/Fonts/segoeuib.ttf", "/System/Library/Fonts/Helvetica.ttc"]
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def render_phone_photo(brand: str, model: str, color: str, variant: int, seed: int) -> ContentFile:
    """Generate a clean studio-style product shot of a phone (demo photos)."""
    rnd = random.Random(seed)
    W, H = 1200, 1200
    base = _hex(COLOR_HEX.get(color, "#94a3b8"))
    backgrounds = [(244, 245, 248), (236, 240, 245), (247, 241, 236), (238, 242, 238)]
    bg = backgrounds[variant % len(backgrounds)]
    img = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(img)
    # soft floor gradient
    for y in range(H):
        t = y / H
        c = tuple(int(bg[i] * (1 - 0.08 * t)) for i in range(3))
        draw.line([(0, y), (W, y)], fill=c)

    pw, ph = 470, 930
    cx, cy = W // 2 + (variant - 1) * 30, H // 2 + 10
    x0, y0 = cx - pw // 2, cy - ph // 2

    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle([x0 + 25, y0 + 45, x0 + pw + 25, y0 + ph + 45], radius=80, fill=120)
    shadow = shadow.filter(ImageFilter.GaussianBlur(35))
    img.paste((40, 40, 50), (0, 0), shadow)
    draw = ImageDraw.Draw(img)

    body = tuple(max(0, min(255, int(v))) for v in base)
    darker = tuple(max(0, int(v * 0.75)) for v in base)
    draw.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=78, fill=darker)
    draw.rounded_rectangle([x0 + 6, y0 + 6, x0 + pw - 6, y0 + ph - 6], radius=72, fill=body)

    if variant % 2 == 0:  # back side with camera module
        mod = [x0 + 40, y0 + 40, x0 + 250, y0 + 250]
        draw.rounded_rectangle(mod, radius=56, fill=tuple(max(0, int(v * 0.85)) for v in base))
        for (lx, ly) in [(95, 95), (195, 95), (95, 195)][: 3 if "pro" in model.lower() or "ultra" in model.lower() else 2]:
            draw.ellipse([x0 + lx - 42, y0 + ly - 42, x0 + lx + 42, y0 + ly + 42], fill=(30, 32, 38))
            draw.ellipse([x0 + lx - 24, y0 + ly - 24, x0 + lx + 24, y0 + ly + 24], fill=(55, 60, 75))
            draw.ellipse([x0 + lx - 9, y0 + ly - 14, x0 + lx + 3, y0 + ly - 2], fill=(140, 150, 170))
        light = tuple(min(255, int(v * 1.15 + 20)) for v in base)
        draw.text((cx, y0 + ph * 0.62), brand.upper(), anchor="mm", font=_font(46), fill=light)
    else:  # front with screen
        draw.rounded_rectangle([x0 + 22, y0 + 22, x0 + pw - 22, y0 + ph - 22], radius=60, fill=(16, 18, 24))
        hue = rnd.choice([(255, 122, 66), (99, 102, 241), (34, 197, 94), (236, 72, 153), (14, 165, 233)])
        screen = Image.new("RGB", (pw - 60, ph - 60))
        sd = ImageDraw.Draw(screen)
        for y in range(ph - 60):
            t = y / (ph - 60)
            sd.line([(0, y), (pw, y)], fill=tuple(int(hue[i] * (1 - t) + 20 * t) for i in range(3)))
        mask = Image.new("L", screen.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, screen.size[0], screen.size[1]], radius=52, fill=255)
        img.paste(screen, (x0 + 30, y0 + 30), mask)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([cx - 70, y0 + 52, cx + 70, y0 + 92], radius=20, fill=(8, 8, 10))
        draw.text((cx, y0 + 300), "09:41", anchor="mm", font=_font(110), fill=(255, 255, 255))
        draw.text((cx, y0 + 390), model, anchor="mm", font=_font(34, bold=False), fill=(255, 255, 255))

    draw.text((60, H - 70), "fonix demo photo", font=_font(26, bold=False), fill=(170, 175, 185))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return ContentFile(buf.getvalue(), name=f"{slugify(model)}-{variant}.jpg")


def render_certificate(name: str, stir: str) -> ContentFile:
    img = Image.new("RGB", (1240, 1754), (252, 252, 250))
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, 1200, 1714], outline=(30, 64, 140), width=6)
    d.rectangle([60, 60, 1180, 1694], outline=(30, 64, 140), width=2)
    d.text((620, 200), "O‘ZBEKISTON RESPUBLIKASI", anchor="mm", font=_font(44), fill=(30, 64, 140))
    d.text((620, 290), "DAVLAT RO‘YXATIDAN O‘TKAZILGANLIK", anchor="mm", font=_font(40), fill=(20, 20, 20))
    d.text((620, 350), "TO‘G‘RISIDA GUVOHNOMA", anchor="mm", font=_font(40), fill=(20, 20, 20))
    d.text((620, 560), name, anchor="mm", font=_font(40), fill=(20, 20, 20))
    d.text((620, 660), f"STIR: {stir}", anchor="mm", font=_font(38, False), fill=(20, 20, 20))
    d.text((620, 760), "Ro‘yxat raqami: 1234567 · 2024", anchor="mm", font=_font(32, False), fill=(60, 60, 60))
    d.text((620, 1500), "NAMUNA / SAMPLE — FONIX DEMO", anchor="mm", font=_font(46), fill=(200, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return ContentFile(buf.getvalue(), name=f"certificate-{stir}.png")


class Command(BaseCommand):
    help = "Seed regions, phone catalog, realistic demo people, stores and listings."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="Delete EVERY non-staff account with its listings before seeding (asks no questions)")
        parser.add_argument("--catalog-only", action="store_true", help="Only load regions, brands, models and logos")
        parser.add_argument("--admin-password", default="admin12345", help="Password for a newly created 'admin'")

    def handle(self, *args, **opts):
        with transaction.atomic():
            self.seed_regions()
            self.seed_catalog()
        if opts["catalog_only"]:
            return
        if opts["reset"]:
            self.reset_people()
        self.rnd = random.Random(2026)
        self.photos = self.load_photo_manifest()
        self.seed_people(opts["admin_password"])
        self.seed_listings()
        self.stdout.write(self.style.SUCCESS("\nFonix demo data is ready."))
        self.stdout.write(f"  Admin Studio: /studio/  -> admin (password unchanged if it already existed)")
        self.stdout.write(f"  Demo accounts use the password: {DEMO_PASSWORD}")

    def seed_regions(self):
        data = json.loads((DATA_DIR / "uz_regions.json").read_text(encoding="utf-8"))
        n_d = 0
        for order, r in enumerate(data["regions"]):
            region, _ = Region.objects.update_or_create(
                slug=r["slug"],
                defaults={"name_uz": r["uz"], "name_ru": r["ru"], "name_en": r["en"],
                          "latitude": Decimal(str(r["lat"])), "longitude": Decimal(str(r["lng"])), "order": order},
            )
            for row in r["districts"]:
                uz, ru, lat, lng = row[:4]
                en = row[4] if len(row) > 4 else uz.translate(LATIN_EN)
                District.objects.update_or_create(
                    region=region, slug=slugify(uz.translate(LATIN_EN)),
                    defaults={"name_uz": uz, "name_ru": ru, "name_en": en,
                              "latitude": Decimal(str(lat)), "longitude": Decimal(str(lng))},
                )
                n_d += 1
        self.stdout.write(f"  regions: {len(data['regions'])}, districts: {n_d}")

    def seed_catalog(self):
        data = json.loads((DATA_DIR / "phone_catalog.json").read_text(encoding="utf-8"))
        n_m = 0
        for order, b in enumerate(data["brands"]):
            brand, _ = Brand.objects.update_or_create(
                slug=slugify(b["name"]),
                defaults={"name": b["name"], "aliases": b["aliases"], "is_popular": b.get("popular", False), "order": order},
            )
            if not brand.logo:
                for ext in ("svg", "png"):
                    logo_path = DATA_DIR / "brand_logos" / f"{brand.slug}.{ext}"
                    if logo_path.exists():
                        brand.logo.save(f"{brand.slug}.{ext}", ContentFile(logo_path.read_bytes()), save=True)
                        break
            for m_order, row in enumerate(b["models"]):
                name, year, mem = row[0], row[1], row[2]
                aliases = row[3] if len(row) > 3 else ""
                PhoneModel.objects.update_or_create(
                    brand=brand, slug=catalog_slug(name),
                    defaults={"name": name, "release_year": year, "memory_options": mem, "aliases": aliases, "order": m_order},
                )
                n_m += 1
        self.stdout.write(f"  brands: {len(data['brands'])}, models: {n_m}")

    # ------------------------------------------------------------------ people
    def reset_people(self):
        users = User.objects.filter(is_staff=False, is_superuser=False)
        for img in ListingImage.objects.filter(listing__seller__in=users):
            img.delete()
        for req in StoreVerificationRequest.objects.filter(user__in=users):
            if req.certificate:
                req.certificate.delete(save=False)
        n = users.count()
        users.delete()
        self.stdout.write(f"  removed {n} non-staff accounts and their listings")

    def _user(self, username, full_name, region_slug=None, verified=True, joined_days=None, **extra):
        rnd = self.rnd
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "full_name": full_name, "email": f"{username.replace('.', '_')}@example.com",
                "phone": f"+998{rnd.choice(['90', '91', '93', '94', '97', '99', '33', '88', '95'])}000{rnd.randint(1000, 9999)}",
                "email_verified": verified, "email_verified_at": timezone.now() if verified else None,
                "date_joined": timezone.now() - timedelta(days=joined_days or rnd.randint(25, 900)),
                "language": "ru" if any("а" <= ch <= "я" or ch in "ёЁ" for ch in full_name.lower()) else "uz",
                **extra,
            },
        )
        if created:
            parts = full_name.split()
            user.first_name, user.last_name = parts[0], " ".join(parts[1:])
            user.set_password(DEMO_PASSWORD)
            user.save()
        user.demo_region = region_slug
        return user, created

    def seed_people(self, admin_password):
        admin, created = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@fonix.local", "full_name": "Fonix Admin", "phone": "+998712000000",
                      "is_staff": True, "is_superuser": True, "email_verified": True},
        )
        if created:
            admin.set_password(admin_password)
            admin.save()
        self.admin = admin

        self.sellers = []
        for username, full_name, region, lang in PRIVATE_SELLERS:
            user, created = self._user(username, full_name, region)
            user.demo_lang = lang
            self.sellers.append(user)
            if created and self.rnd.random() < 0.35:
                adjust_balance(user, self.rnd.choice([30_000, 50_000, 100_000]), "topup",
                               "To‘ldirish (@fonix_tech orqali)", created_by=admin)

        self.stores = []
        for username, store_name, d in STORES:
            user, created = self._user(username, d["director"], d["region"], joined_days=self.rnd.randint(200, 800),
                                       is_official=True)
            region = Region.objects.get(slug=d["region"])
            StoreProfile.objects.update_or_create(user=user, defaults={
                "store_name": store_name, "legal_name": d["legal_name"], "stir": d["stir"], "address": d["address"],
                "region": region, "latitude": Decimal(d["lat"]), "longitude": Decimal(d["lng"]),
                "working_hours": d["hours"], "description": d["about"],
                "verified_at": timezone.now() - timedelta(days=self.rnd.randint(60, 300)),
            })
            if not user.verification_requests.exists():
                StoreVerificationRequest.objects.create(
                    user=user, business_type=d["business_type"], store_name=store_name, legal_name=d["legal_name"],
                    stir=d["stir"], director_name=d["director"], address=d["address"], contact_phone=user.phone,
                    certificate=render_certificate(d["legal_name"], d["stir"]), status="approved",
                    reviewed_by=admin, reviewed_at=timezone.now() - timedelta(days=self.rnd.randint(60, 300)),
                )
            if created:
                adjust_balance(user, self.rnd.choice([300_000, 500_000]), "topup", "To‘ldirish (@fonix_tech orqali)",
                               created_by=admin)
            user.demo_store = d
            self.stores.append(user)

        # Accounts that demonstrate Admin Studio features
        self._user("komil.rasulov", "Komil Rasulov", verified=False, joined_days=1)
        self._user("dina.safarova", "Дина Сафарова", verified=False, joined_days=2)
        banned, _c = self._user("tezkor_savdo", "Tezkor Savdo", "toshkent-shahri", upload_banned=True,
                                upload_ban_reason="Bir xil e’lonni ko‘p marta joylashtirish (spam).")
        self.banned = banned
        applicant, _c = self._user("ipoint_namangan", "Alisher Nazarov", "namangan", joined_days=40)
        if not applicant.verification_requests.exists():
            StoreVerificationRequest.objects.create(
                user=applicant, business_type="mchj", store_name="iPoint Namangan",
                legal_name="“IPOINT NAMANGAN” MChJ", stir="309552184", director_name="Alisher Nazarov",
                address="Namangan sh., Uychi ko‘chasi, 14-uy", contact_phone=applicant.phone,
                certificate=render_certificate("“IPOINT NAMANGAN” MChJ", "309552184"),
                note="Namangan shahrida 2 ta filialimiz bor. Asosan yangi va ishlatilgan iPhone sotamiz.",
            )
        self.stdout.write(f"  people: {User.objects.filter(is_staff=False).count()} (+ admin)")

    # ---------------------------------------------------------------- photos
    def load_photo_manifest(self):
        path = DATA_DIR / "demo_photos" / "manifest.json"
        if not path.exists():
            self.stdout.write(self.style.WARNING("  data/demo_photos is empty: run `manage.py fetch_demo_photos` for real photos"))
            return {}
        manifest = json.loads(path.read_text(encoding="utf-8"))
        return {name: entries for name, entries in manifest.items() if len(entries) >= 2}

    def attach_photos(self, listing, full_name, count):
        rnd = random.Random(listing.pk * 7919)
        entries = list(self.photos.get(full_name, []))
        if len(entries) < 5:
            for sibling in PHOTO_SIBLINGS.get(full_name, []):
                entries += self.photos.get(sibling, [])
        chosen = rnd.sample(entries, min(count, len(entries))) if entries else []
        for order, entry in enumerate(chosen):
            img = Image.open(DATA_DIR / "demo_photos" / entry["file"]).convert("RGB")
            # Small per-listing variation so listings of the same model are not pixel-identical
            w, h = img.size
            l, t = int(w * rnd.uniform(0, 0.06)), int(h * rnd.uniform(0, 0.06))
            r, b = w - int(w * rnd.uniform(0, 0.06)), h - int(h * rnd.uniform(0, 0.06))
            img = img.crop((l, t, r, b))
            img = ImageEnhance.Brightness(img).enhance(rnd.uniform(0.95, 1.06))
            img = ImageEnhance.Contrast(img).enhance(rnd.uniform(0.96, 1.05))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=90)
            self._save_image(listing, ContentFile(buf.getvalue(), name=f"photo-{order}.jpg"), order)
        if not chosen:  # offline fallback: generated studio render
            for order in range(count):
                self._save_image(listing, render_phone_photo(listing.brand.name, listing.model_name, listing.color, order,
                                                             seed=listing.pk * 10 + order), order)

    @staticmethod
    def _save_image(listing, content, order):
        processed = process_image(content)
        ListingImage.objects.create(listing=listing, image=processed.image, thumbnail=processed.thumbnail,
                                    width=processed.width, height=processed.height, order=order)

    # ---------------------------------------------------------------- listings
    def _model(self, full_name):
        for m in PhoneModel.objects.select_related("brand"):
            if m.full_name == full_name:
                return m
        raise PhoneModel.DoesNotExist(full_name)

    def _short_name(self, model):
        if model.brand.name in ("Apple", "Samsung", "Google", "Xiaomi"):
            return model.name
        return f"{model.brand.name} {model.name}"

    def _price(self, full_name, storage, condition, battery, has_box, rnd, store=False):
        ram, storages, new_usd, used_usd, _colors = PRICE_TABLE[full_name]
        usd = (new_usd if condition == "new" else used_usd) * (1 + 0.12 * storages.index(storage))
        if condition == "used":
            if battery and battery < 80:
                usd *= 0.88
            elif battery and battery < 86:
                usd *= 0.94
            usd *= 1.03 if has_box else 0.98
        if store:
            usd *= 1.04
        usd *= rnd.uniform(0.95, 1.05)
        return int(round(usd * USD_UZS / 50_000) * 50_000)

    def _battery(self, model, condition, rnd):
        if condition == "new":
            return 100
        if model.brand.name != "Apple":
            return None
        age = max(0, 2026 - (model.release_year or 2022))
        return max(74, min(100, 100 - age * 4 - rnd.randint(0, 6)))

    def _describe(self, lang, model, condition, battery, has_box, imei, rnd, store=None):
        name = self._short_name(model)
        iphone = model.brand.name == "Apple"
        if store is not None:
            pool = STORE_TEXT_USED if condition == "used" else STORE_TEXT_NEW
            lines = [pool[0]] + rnd.sample(pool[1:], 3)
            return "\n".join(s.format(address=store["address"], battery=battery or 100) for s in lines)
        if condition == "new":
            text = NEW_TEXT[lang]
            intro = f"{name} — " + ("yangi." if lang == "uz" else "новый.")
            return " ".join([intro] + rnd.sample(text[:4], 2) + ([text[4]] if imei == "registered" else []) + [text[5]])
        t = USED_TEXT[lang]
        first = [rnd.choice(t["intro"]).format(model=name), rnd.choice(t["state"])]
        second = [rnd.choice(t["battery_iphone"]).format(battery=battery) if iphone else rnd.choice(t["battery_other"]),
                  rnd.choice(t["unlock_iphone"] if iphone else t["unlock_other"])]
        third = [rnd.choice(t["box_yes"] if has_box else t["box_no"])]
        if imei == "registered":
            third.append(rnd.choice(t["imei"]))
        last = [s for s in (rnd.choice(t["reason"]), rnd.choice(t["deal"])) if s]
        return "\n".join(" ".join(part) for part in (first, second, third, last))

    def _location(self, user, region, rnd):
        districts = list(region.districts.all())
        district = rnd.choice(districts)
        lat = (district.latitude + Decimal(rnd.randint(-250, 250)) / Decimal(100000)).quantize(Decimal("0.001"))
        lng = (district.longitude + Decimal(rnd.randint(-250, 250)) / Decimal(100000)).quantize(Decimal("0.001"))
        return district, lat, lng

    def _create_listing(self, seller, model, condition, storage, color, price, battery, has_box, imei, description,
                        region, district, lat, lng, exact, status, days_ago, rnd, photos=3, reason=""):
        now = timezone.now()
        published = now - timedelta(days=days_ago, hours=rnd.randint(0, 23), minutes=rnd.randint(0, 59))
        listing = Listing(
            seller=seller, brand=model.brand, phone_model=model, condition=condition, ram_gb=PRICE_TABLE[model.full_name][0],
            storage_gb=storage, color=color, price=price, is_negotiable=rnd.random() < 0.45, battery_health=battery,
            has_box=has_box, imei_status=imei, description=description, region=region, district=district,
            latitude=lat, longitude=lng, exact_location=exact, status=status,
            submitted_at=published - timedelta(minutes=rnd.randint(20, 300)),
        )
        if status in (Listing.Status.APPROVED, Listing.Status.SOLD):
            listing.published_at = published
            listing.moderated_by, listing.moderated_at = self.admin, published
            listing.views_count = int((days_ago + 1) * rnd.uniform(6, 38))
            listing.contact_views = int(listing.views_count * rnd.uniform(0.04, 0.14))
        elif status == Listing.Status.REJECTED:
            listing.rejection_reason = reason
            listing.moderated_by, listing.moderated_at = self.admin, now - timedelta(hours=rnd.randint(2, 30))
        else:
            listing.submitted_at = now - timedelta(minutes=rnd.randint(15, 900))
        listing.save()
        self.attach_photos(listing, model.full_name, photos)
        return listing

    def seed_listings(self):
        demo_names = [u.username for u in self.sellers + self.stores]
        if Listing.objects.filter(seller__username__in=demo_names).exists():
            self.stdout.write("  demo listings already exist (use --reset to recreate)")
            return
        rnd = self.rnd
        available = [name for name in PRICE_TABLE if name in self.photos] or list(PRICE_TABLE)
        weights = [POPULARITY.get(n, 1) for n in available]
        created = []

        # Private sellers: 1–4 listings each, mostly used phones
        for seller in self.sellers:
            region = Region.objects.get(slug=seller.demo_region)
            for _ in range(rnd.choices([1, 2, 3, 4], weights=[3, 4, 2, 1])[0]):
                full_name = rnd.choices(available, weights=weights)[0]
                model = self._model(full_name)
                ram, storages, new_usd, _used, colors = PRICE_TABLE[full_name]
                condition = "new" if new_usd and rnd.random() < 0.15 else "used"
                storage = rnd.choices(storages, weights=[5, 3, 1][: len(storages)])[0]
                battery = self._battery(model, condition, rnd)
                has_box = condition == "new" or rnd.random() < 0.55
                imei = rnd.choices(["registered", "unknown", "not_registered"], weights=[85, 10, 5])[0]
                price = self._price(full_name, storage, condition, battery, has_box, rnd)
                if imei == "not_registered":
                    price = int(round(price * 0.85 / 50_000) * 50_000)
                district, lat, lng = self._location(seller, region, rnd)
                status = rnd.choices(["approved", "pending", "sold"], weights=[80, 13, 7])[0]
                listing = self._create_listing(
                    seller, model, condition, storage, rnd.choice(colors), price, battery, has_box, imei,
                    self._describe(seller.demo_lang, model, condition, battery, has_box, imei, rnd),
                    region, district, lat, lng, False, status, rnd.randint(0, 45), rnd, photos=rnd.randint(3, 5),
                )
                created.append(listing)

        # Official stores: new stock (PhoneLab sells checked used devices), exact shop location
        for store_user in self.stores:
            d = store_user.demo_store
            region = Region.objects.get(slug=d["region"])
            district = region.districts.filter(name_uz=d["district"]).first() or region.districts.first()
            used_store = store_user.username in USED_STORES
            for full_name in STORE_STOCK[store_user.username]:
                if full_name not in self.photos and self.photos:
                    continue
                model = self._model(full_name)
                ram, storages, new_usd, _used, colors = PRICE_TABLE[full_name]
                condition = "used" if used_store or not new_usd else "new"
                for storage in storages[: rnd.choice([1, 2])]:
                    battery = self._battery(model, condition, rnd) if condition == "used" else 100
                    if used_store and battery:
                        battery = max(battery, 85)
                    price = self._price(full_name, storage, condition, battery, True, rnd, store=True)
                    listing = self._create_listing(
                        store_user, model, condition, storage, rnd.choice(colors), price, battery, True, "registered",
                        self._describe("uz", model, condition, battery, True, "registered", rnd, store=d),
                        region, district, Decimal(d["lat"]), Decimal(d["lng"]), True, "approved", rnd.randint(0, 30), rnd,
                        photos=rnd.randint(3, 5),
                    )
                    created.append(listing)

        # Rejected examples (shows the moderator feedback flow)
        for i, (text, reason) in enumerate(REJECTED_SAMPLES):
            seller = self.banned if i == 0 else rnd.choice(self.sellers)
            full_name = rnd.choice(available)
            model = self._model(full_name)
            ram, storages, _n, _u, colors = PRICE_TABLE[full_name]
            region = Region.objects.get(slug=getattr(seller, "demo_region", None) or "toshkent-shahri")
            district, lat, lng = self._location(seller, region, rnd)
            price = self._price(full_name, storages[0], "used", None, False, rnd)
            if "ниже рынка" in text:
                price = int(price * 0.35 // 50_000 * 50_000)
            self._create_listing(seller, model, "used", storages[0], rnd.choice(colors), price, None, False, "unknown",
                                 text, region, district, lat, lng, False, "rejected", rnd.randint(1, 5), rnd,
                                 photos=1, reason=reason)

        # TOP promotions paid from wallets, with different bump times
        approved = [l for l in created if l.status == "approved"]
        for listing in rnd.sample(approved, min(12, len(approved))):
            days = rnd.choice([3, 7, 14])
            price = next(t["price"] for t in settings.PROMOTION_TIERS if t["days"] == days)
            seller = listing.seller
            seller.refresh_from_db()
            if seller.balance < price:
                adjust_balance(seller, price, "topup", "To‘ldirish (@fonix_tech orqali)", created_by=self.admin)
            purchase_promotion(seller, listing, days)
            Listing.objects.filter(pk=listing.pk).update(
                bumped_at=timezone.now() - timedelta(hours=rnd.randint(0, 40), minutes=rnd.randint(0, 59)))

        counts = {s: Listing.objects.filter(status=s).count() for s in ("approved", "pending", "rejected", "sold")}
        self.stdout.write(f"  listings: {sum(counts.values())} {counts}, photos: {ListingImage.objects.count()}")
