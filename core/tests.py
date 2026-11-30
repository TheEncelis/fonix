"""End-to-end tests for the core Fonix flows.

Run with:  python manage.py test
"""

import io
import json
import shutil
import tempfile
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import StoreVerificationRequest, User
from accounts.utils import make_email_token, suggest_username
from accounts.validators import normalize_uz_phone
from catalog.models import Brand, District, PhoneModel, Region
from catalog.search import resolve_query
from listings.models import Listing
from wallet.services import InsufficientFunds, adjust_balance, purchase_promotion

TMP_MEDIA = tempfile.mkdtemp(prefix="fonix-test-media-")


def make_image(fmt="JPEG", size=(2400, 1800), color=(200, 30, 30)):
    buf = io.BytesIO()
    img = Image.new("RGB", size, color)
    if fmt == "HEIF":
        from pillow_heif import from_pillow

        from_pillow(img).save(buf, quality=80)
    else:
        img.save(buf, format=fmt)
    buf.seek(0)
    ext = {"JPEG": "jpg", "PNG": "png", "HEIF": "heic", "WEBP": "webp"}[fmt]
    buf.name = f"photo.{ext}"
    return buf


@override_settings(
    MEDIA_ROOT=TMP_MEDIA,
    PRIVATE_MEDIA_ROOT=TMP_MEDIA + "/private",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    LANGUAGE_CODE="en",
)
class FonixTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.region = Region.objects.create(slug="toshkent", name_uz="Toshkent", name_ru="Ташкент", name_en="Tashkent",
                                           latitude=41.3, longitude=69.27)
        cls.district = District.objects.create(region=cls.region, slug="chilonzor", name_uz="Chilonzor",
                                               name_ru="Чиланзар", name_en="Chilanzar", latitude=41.275, longitude=69.204)
        cls.apple = Brand.objects.create(name="Apple", aliases="iphone, ayfon, айфон")
        cls.samsung = Brand.objects.create(name="Samsung", aliases="самсунг, galaxy")
        cls.ip15pm = PhoneModel.objects.create(brand=cls.apple, name="iPhone 15 Pro Max", memory_options="8/256")
        cls.ip15 = PhoneModel.objects.create(brand=cls.apple, name="iPhone 15")
        cls.s24 = PhoneModel.objects.create(brand=cls.samsung, name="Galaxy S24+")
        cls.seller = User.objects.create_user("seller", "seller@example.com", "Str0ngPass!x", full_name="Ali Valiyev",
                                              phone="+998901112233", email_verified=True)
        cls.admin = User.objects.create_user("boss", "boss@example.com", "Str0ngPass!x", full_name="Boss",
                                             phone="+998901112244", email_verified=True, is_staff=True, is_superuser=True)

    def listing_payload(self, **overrides):
        data = {
            "brand": self.apple.pk, "phone_model": self.ip15pm.pk, "condition": "used", "ram_gb": 8,
            "storage_gb": 256, "color": "black", "price": "12 500 000", "battery_health": 90,
            "imei_status": "registered", "region": self.region.pk, "district": self.district.pk,
            "description": "Great phone", "telegram": "",
        }
        data.update(overrides)
        return data


class CatalogSearchTests(FonixTestCase):
    def test_phonetic_and_cyrillic_aliases(self):
        self.assertEqual(resolve_query("айфон").brand_ids, [self.apple.pk])
        self.assertEqual(resolve_query("ayfon 15 pro maks").model_ids, [self.ip15pm.pk])
        self.assertEqual(resolve_query("Айфон 15 про макс 256гб").model_ids, [self.ip15pm.pk])
        self.assertEqual(resolve_query("iphone 15").model_ids, [self.ip15.pk])
        self.assertEqual(resolve_query("самсунг s24+").model_ids, [self.s24.pk])

    def test_typo_and_stopwords(self):
        self.assertEqual(resolve_query("samsumg").brand_ids, [self.samsung.pk])
        self.assertEqual(resolve_query("best camera phone").brand_ids, [])


class AccountTests(FonixTestCase):
    def test_phone_normalisation(self):
        self.assertEqual(normalize_uz_phone("90 123 45 67"), "+998901234567")
        self.assertEqual(normalize_uz_phone("+998 (90) 123-45-67"), "+998901234567")

    def test_username_suggestion_is_unique(self):
        self.assertEqual(suggest_username("Ali Valiyev"), "ali_valiyev")
        User.objects.create_user("ali_valiyev", "x@example.com", "pass", phone="+998901112255")
        self.assertEqual(suggest_username("Ali Valiyev"), "ali_valiyev2")
        self.assertEqual(suggest_username("Шахзод Каримов"), "shaxzod_karimov")

    def test_register_sends_verification_and_blocks_posting(self):
        resp = self.client.post(reverse("accounts:register"), {
            "full_name": "Test User", "username": "", "email": "new@example.com", "phone": "93 555 66 77",
            "password": "Sup3r-secret-pass", "accept_terms": "on",
        })
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.username, "test_user")
        self.assertEqual(user.phone, "+998935556677")
        self.assertFalse(user.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        # Unverified users are redirected away from the listing form
        resp = self.client.get(reverse("listings:create"))
        self.assertRedirects(resp, reverse("accounts:verify_notice") + "?next=" + reverse("listings:create"), fetch_redirect_response=False)
        # Confirm the email with the signed token
        self.client.get(reverse("accounts:verify_email", args=[make_email_token(user)]))
        user.refresh_from_db()
        self.assertTrue(user.email_verified)

    def test_invalid_phone_rejected(self):
        resp = self.client.post(reverse("accounts:register"), {
            "full_name": "X", "email": "x@example.com", "phone": "+7 999 123 45 67",
            "password": "Sup3r-secret-pass", "accept_terms": "on",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertIn("phone", resp.context["form"].errors)

    def test_login_with_email(self):
        ok = self.client.login(username="SELLER@example.com", password="Str0ngPass!x")
        self.assertTrue(ok)


class ListingLifecycleTests(FonixTestCase):
    def test_create_with_heic_and_png_photos(self):
        self.client.force_login(self.seller)
        data = self.listing_payload()
        data["photos"] = [make_image("HEIF"), make_image("PNG", (800, 600))]
        resp = self.client.post(reverse("listings:create"), data)
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", {}) and resp.context["form"].errors)
        listing = Listing.objects.get()
        self.assertEqual(listing.status, Listing.Status.PENDING)
        self.assertEqual(listing.price, 12_500_000)
        self.assertEqual(listing.title, "Apple iPhone 15 Pro Max 8/256 GB")
        imgs = list(listing.images.all())
        self.assertEqual(len(imgs), 2)
        for img in imgs:
            self.assertTrue(img.image.name.endswith(".webp"))
            self.assertLessEqual(max(img.width, img.height), 1600)
        # C2C location is coarse (not an exact pin)
        self.assertFalse(listing.exact_location)
        # Pending listings are not public
        self.client.logout()
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 404)

    def test_model_must_match_brand_and_photo_required(self):
        self.client.force_login(self.seller)
        resp = self.client.post(reverse("listings:create"), self.listing_payload(phone_model=self.s24.pk))
        form = resp.context["form"]
        self.assertIn("phone_model", form.errors)
        self.assertIn("photos", form.errors)

    def test_other_model_fallback(self):
        self.client.force_login(self.seller)
        data = self.listing_payload(phone_model="", custom_model="Galaxy M55", brand=self.samsung.pk)
        data["photos"] = [make_image()]
        self.client.post(reverse("listings:create"), data)
        listing = Listing.objects.get()
        self.assertIsNone(listing.phone_model)
        self.assertEqual(listing.custom_model, "Galaxy M55")

    def _make_listing(self, status=Listing.Status.PENDING):
        listing = Listing.objects.create(
            seller=self.seller, brand=self.apple, phone_model=self.ip15, condition="new", ram_gb=6, storage_gb=128,
            color="blue", price=9_000_000, region=self.region, district=self.district, status=status,
        )
        from listings.models import ListingImage
        from core.images import process_image

        p = process_image(make_image())
        ListingImage.objects.create(listing=listing, image=p.image, thumbnail=p.thumbnail, width=p.width, height=p.height)
        return listing

    def test_moderation_reject_then_resubmit_then_approve(self):
        listing = self._make_listing()
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("studio:listing_action", args=[listing.pk]), {"action": "reject", "reason": "short"})
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.PENDING)  # reason too short
        self.client.post(reverse("studio:listing_action", args=[listing.pk]),
                         {"action": "reject", "reason": "Please mention battery health and upload clearer photos"})
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.REJECTED)
        self.assertEqual(len(mail.outbox), 1)

        # Seller sees the reason and resubmits through the edit form
        self.client.force_login(self.seller)
        dash = self.client.get(reverse("accounts:dashboard"))
        self.assertContains(dash, "Please mention battery health")
        data = self.listing_payload(phone_model=self.ip15.pk, ram_gb=6, storage_gb=128, battery_health=95)
        self.client.post(reverse("listings:edit", args=[listing.pk]), data)
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.PENDING)
        self.assertEqual(listing.rejection_reason, "")

        self.client.force_login(self.admin)
        self.client.post(reverse("studio:listing_action", args=[listing.pk]), {"action": "approve"})
        listing.refresh_from_db()
        self.assertEqual(listing.status, Listing.Status.APPROVED)
        self.client.logout()
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code, 200)
        contact = self.client.get(reverse("listings:contact", args=[listing.pk])).json()
        self.assertEqual(contact["phone"], "+998901112233")

    def test_upload_ban_blocks_create_and_edit(self):
        listing = self._make_listing(Listing.Status.REJECTED)
        self.seller.upload_banned = True
        self.seller.upload_ban_reason = "Spam"
        self.seller.save()
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("listings:create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("listings:edit", args=[listing.pk]), self.listing_payload()).status_code, 403)

    def test_search_uses_aliases_and_hides_unapproved(self):
        approved = self._make_listing(Listing.Status.APPROVED)
        self._make_listing(Listing.Status.PENDING)
        resp = self.client.get(reverse("listings:list"), {"q": "айфон 15"})
        self.assertEqual(list(resp.context["page"].object_list), [approved])
        resp = self.client.get(reverse("listings:list"), {"q": "samsung"})
        self.assertEqual(len(resp.context["page"].object_list), 0)

    def test_studio_requires_staff(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("studio:dashboard")).status_code, 404)


class WalletTests(FonixTestCase):
    def test_promotion_purchase_and_insufficient_funds(self):
        listing = Listing.objects.create(
            seller=self.seller, brand=self.apple, phone_model=self.ip15, condition="new", ram_gb=6, storage_gb=128,
            color="blue", price=9_000_000, region=self.region, district=self.district, status=Listing.Status.APPROVED,
        )
        with self.assertRaises(InsufficientFunds):
            purchase_promotion(self.seller, listing, 7)
        adjust_balance(self.seller, 40_000, "topup", "test", created_by=self.admin)
        promo = purchase_promotion(self.seller, listing, 7)
        self.seller.refresh_from_db()
        listing.refresh_from_db()
        self.assertEqual(self.seller.balance, 10_000)
        self.assertTrue(listing.is_promoted)
        self.assertEqual(promo.price, 30_000)
        self.assertEqual(self.seller.transactions.count(), 2)

    def test_admin_topup_through_studio(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("studio:user_detail", args=[self.seller.pk]),
                         {"kind": "topup", "amount": 100000, "description": "Payme #1"})
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.balance, 100_000)


class StoreVerificationTests(FonixTestCase):
    def test_apply_and_approve_official_store(self):
        self.client.force_login(self.seller)
        cert = make_image("PNG", (600, 800))
        cert.name = "guvohnoma.png"
        resp = self.client.post(reverse("accounts:apply_official"), {
            "business_type": "mchj", "store_name": "Ali Phones", "legal_name": "ALI PHONES MChJ",
            "stir": "301234567", "director_name": "Ali Valiyev", "address": "Tashkent",
            "contact_phone": "+998712000000", "certificate": cert,
        })
        self.assertEqual(resp.status_code, 302)
        req = StoreVerificationRequest.objects.get()
        self.assertEqual(req.status, "pending")
        # Certificate is private: not under MEDIA_ROOT/URL, only streamed to staff
        self.assertEqual(self.client.get(reverse("studio:verification_file", args=[req.pk])).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("studio:verification_file", args=[req.pk])).status_code, 200)
        self.client.post(reverse("studio:verification_action", args=[req.pk]), {"action": "approve"})
        self.seller.refresh_from_db()
        self.assertTrue(self.seller.is_official)
        self.assertEqual(self.seller.store.stir, "301234567")

    def test_company_stir_validation(self):
        self.client.force_login(self.seller)
        resp = self.client.post(reverse("accounts:apply_official"), {
            "business_type": "mchj", "store_name": "X", "legal_name": "X", "stir": "12345",
            "director_name": "X", "address": "X", "contact_phone": "+998712000000",
            "certificate": make_image("PNG"),
        })
        self.assertIn("stir", resp.context["form"].errors)


class AssistantTests(FonixTestCase):
    def test_guest_is_asked_to_login_without_calling_api(self):
        with mock.patch("assistant.views.call_deepseek") as api:
            resp = self.client.post(reverse("assistant:chat"), json.dumps({"messages": [{"role": "user", "content": "hi"}]}),
                                    content_type="application/json")
        self.assertEqual(resp.status_code, 401)
        api.assert_not_called()

    def test_only_relevant_approved_listings_are_sent(self):
        Listing.objects.create(
            seller=self.seller, brand=self.apple, phone_model=self.ip15, condition="used", ram_gb=6, storage_gb=128,
            color="blue", price=7_000_000, region=self.region, district=self.district, status=Listing.Status.APPROVED,
        )
        Listing.objects.create(
            seller=self.seller, brand=self.samsung, phone_model=self.s24, condition="used", ram_gb=12, storage_gb=256,
            color="black", price=8_000_000, region=self.region, district=self.district, status=Listing.Status.APPROVED,
        )
        self.client.force_login(self.seller)
        with mock.patch("assistant.views.call_deepseek", return_value={"content": "ok", "sources": []}) as api:
            resp = self.client.post(reverse("assistant:chat"),
                                    json.dumps({"messages": [{"role": "user", "content": "б/у айфон до 8 млн"}]}),
                                    content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        system_prompt = api.call_args[0][0][0]["content"]
        self.assertIn("iPhone 15", system_prompt)
        self.assertNotIn("Galaxy S24", system_prompt)
        # The reply did not link any listing, so no cards are shown
        self.assertEqual(resp.json()["listings"], [])

    def _chat(self, messages, reply):
        with mock.patch("assistant.views.call_deepseek", return_value={"content": reply, "sources": []}) as api:
            resp = self.client.post(reverse("assistant:chat"), json.dumps({"messages": messages}),
                                    content_type="application/json")
        return resp.json(), api.call_args[0][0][0]["content"]

    def test_cards_only_for_linked_listings_and_no_carryover_for_general_questions(self):
        ip = Listing.objects.create(
            seller=self.seller, brand=self.apple, phone_model=self.ip15, condition="used", ram_gb=6, storage_gb=128,
            color="blue", price=7_000_000, region=self.region, district=self.district, status=Listing.Status.APPROVED,
        )
        self.client.force_login(self.seller)
        first = [{"role": "user", "content": "iPhone 15 tavsiya qiling"}]
        data, _prompt = self._chat(first, f"Ushbu e’lonni ko‘ring: [iPhone 15](http://testserver{ip.get_absolute_url()})")
        self.assertEqual([c["id"] for c in data["listings"]], [ip.pk])

        # A general question after a shopping one must not bring the phones back
        history = first + [{"role": "assistant", "content": "..."}, {"role": "user", "content": "IMEI nima?"}]
        data, prompt = self._chat(history, "IMEI — qurilmaning 15 xonali identifikatsiya raqami.")
        self.assertEqual(data["listings"], [])
        self.assertNotIn(ip.get_absolute_url(), prompt)

        # ...but a real follow-up keeps the previous filters
        history[-1] = {"role": "user", "content": "arzonroqlari bormi?"}
        _data, prompt = self._chat(history, "...")
        self.assertIn(ip.get_absolute_url(), prompt)


class UsernameAutofillTests(FonixTestCase):
    def test_email_typed_into_username_keeps_only_local_part(self):
        resp = self.client.post(reverse("accounts:register"), {
            "full_name": "John Cena", "username": "johncena12@gmail.com", "email": "johncena12@gmail.com",
            "phone": "+998901234500", "password": "Sup3r-secret-pass", "accept_terms": "on",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(User.objects.filter(username="johncena12").exists())

    def test_suggestion_from_email_has_no_domain(self):
        self.assertEqual(suggest_username("", "johncena12@gmail.com"), "johncena12")


class TopBumpTests(FonixTestCase):
    def _listing(self, **kw):
        from django.utils import timezone
        from datetime import timedelta
        defaults = dict(seller=self.seller, brand=self.apple, phone_model=self.ip15, condition="used", ram_gb=6,
                        storage_gb=128, color="blue", price=7_000_000, region=self.region, district=self.district,
                        status=Listing.Status.APPROVED, published_at=timezone.now() - timedelta(days=2))
        defaults.update(kw)
        return Listing.objects.create(**defaults)

    def test_bump_moves_listing_first_and_respects_12h_cooldown(self):
        from datetime import timedelta
        from django.utils import timezone

        future = timezone.now() + timedelta(days=5)
        old = self._listing(top_until=future, bumped_at=timezone.now() - timedelta(hours=13))
        fresh = self._listing(top_until=future, bumped_at=timezone.now() - timedelta(hours=1))
        plain = self._listing()
        order = list(Listing.objects.public().top_first("-published_at").values_list("pk", flat=True))
        self.assertEqual(order, [fresh.pk, old.pk, plain.pk])

        self.client.force_login(self.seller)
        self.client.post(reverse("listings:bump", args=[old.pk]))
        order = list(Listing.objects.public().top_first("-published_at").values_list("pk", flat=True))
        self.assertEqual(order[0], old.pk)

        # Second bump within 12 hours is refused
        old.refresh_from_db()
        first_bump = old.bumped_at
        self.client.post(reverse("listings:bump", args=[old.pk]))
        old.refresh_from_db()
        self.assertEqual(old.bumped_at, first_bump)
        self.assertFalse(old.can_bump)

        # Listings without active TOP cannot be bumped
        self.client.post(reverse("listings:bump", args=[plain.pk]))
        plain.refresh_from_db()
        self.assertIsNone(plain.bumped_at)

    def test_new_paid_top_starts_at_first_position(self):
        listing = self._listing()
        adjust_balance(self.seller, 50_000, "topup", "test", created_by=self.admin)
        purchase_promotion(self.seller, listing, 3)
        listing.refresh_from_db()
        self.assertIsNotNone(listing.bumped_at)
        self.assertFalse(listing.can_bump)  # bump becomes available 12 h after the TOP started


class BrandLogoFormTests(FonixTestCase):
    SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'

    def test_upload_then_remove_logo(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from studio.forms import BrandForm

        brand = Brand.objects.create(name="Testbrand")
        self.assertNotIn("remove_logo", BrandForm(instance=brand).fields)

        data = {"name": "Testbrand", "aliases": "", "is_active": "on", "order": "5"}
        form = BrandForm(data, {"logo": SimpleUploadedFile("x.svg", self.SVG, "image/svg+xml")}, instance=brand)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        brand.refresh_from_db()
        self.assertTrue(brand.logo.name.endswith("testbrand.svg"))
        self.assertIn("remove_logo", BrandForm(instance=brand).fields)

        # Saving without a new file keeps the logo
        form = BrandForm(data, {}, instance=brand)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        brand.refresh_from_db()
        self.assertTrue(brand.logo)

        form = BrandForm({**data, "remove_logo": "on"}, {}, instance=brand)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        brand.refresh_from_db()
        self.assertFalse(brand.logo)
