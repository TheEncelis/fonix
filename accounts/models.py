import os

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .validators import validate_uz_phone, validate_telegram_username


class PrivateMediaStorage(FileSystemStorage):
    """Storage outside MEDIA_ROOT. Reads the setting lazily so tests can override it."""

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)


private_storage = PrivateMediaStorage()


class FonixUserManager(UserManager):
    def get_by_natural_key(self, username):
        return self.get(**{f"{self.model.USERNAME_FIELD}__iexact": username})


class User(AbstractUser):
    """A single unified account: every user can buy *and* sell (OLX-style)."""

    full_name = models.CharField(_("Full name"), max_length=120)
    email = models.EmailField(_("Email address"), unique=True)
    phone = models.CharField(_("Phone number"), max_length=13, validators=[validate_uz_phone])
    telegram = models.CharField(
        _("Telegram username"), max_length=33, blank=True, validators=[validate_telegram_username]
    )

    email_verified = models.BooleanField(_("Email verified"), default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)

    is_official = models.BooleanField(_("Official store"), default=False, db_index=True)

    upload_banned = models.BooleanField(_("Upload banned"), default=False)
    upload_ban_reason = models.CharField(_("Upload ban reason"), max_length=255, blank=True)
    is_suspended = models.BooleanField(_("Suspended"), default=False)
    suspension_reason = models.CharField(_("Suspension reason"), max_length=255, blank=True)

    balance = models.BigIntegerField(_("Wallet balance (UZS)"), default=0)
    language = models.CharField(_("Preferred language"), max_length=5, default="uz")

    objects = FonixUserManager()

    REQUIRED_FIELDS = ["email"]

    class Meta:
        verbose_name = _("User")
        verbose_name_plural = _("Users")

    def __str__(self):
        return self.display_name

    @property
    def display_name(self) -> str:
        if self.is_official and hasattr(self, "store") and self.store.store_name:
            return self.store.store_name
        return self.full_name or self.username

    @property
    def initials(self) -> str:
        parts = [p for p in (self.display_name or "").split() if p]
        letters = "".join(p[0] for p in parts[:2]).upper()
        return letters or self.username[:1].upper()

    @property
    def can_post_listings(self) -> bool:
        return self.email_verified and not self.upload_banned and not self.is_suspended

    @property
    def phone_display(self) -> str:
        from .validators import format_uz_phone

        return format_uz_phone(self.phone)

    def get_absolute_url(self):
        return reverse("accounts:seller", args=[self.username])

    def mark_email_verified(self):
        self.email_verified = True
        self.email_verified_at = timezone.now()
        self.save(update_fields=["email_verified", "email_verified_at"])


class StoreProfile(models.Model):
    """Extended public profile unlocked for verified Official Stores (B2C)."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="store")
    store_name = models.CharField(_("Store name"), max_length=120)
    legal_name = models.CharField(_("Legal name"), max_length=200)
    stir = models.CharField(_("STIR (INN)"), max_length=14)
    description = models.TextField(_("About the store"), blank=True, max_length=1500)
    address = models.CharField(_("Address"), max_length=255, blank=True)
    region = models.ForeignKey("catalog.Region", null=True, blank=True, on_delete=models.SET_NULL)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    website = models.URLField(_("Website"), blank=True)
    telegram = models.CharField(_("Telegram"), max_length=64, blank=True)
    instagram = models.CharField(_("Instagram"), max_length=64, blank=True)
    working_hours = models.CharField(_("Working hours"), max_length=120, blank=True)
    verified_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = _("Store profile")

    def __str__(self):
        return self.store_name

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def telegram_url(self):
        handle = (self.telegram or "").lstrip("@").replace("https://t.me/", "")
        return f"https://t.me/{handle}" if handle else ""

    @property
    def instagram_url(self):
        handle = (self.instagram or "").lstrip("@").replace("https://instagram.com/", "")
        return f"https://instagram.com/{handle}" if handle else ""


class StoreVerificationRequest(models.Model):
    class BusinessType(models.TextChoices):
        YATT = "yatt", _("YATT (Individual entrepreneur)")
        MCHJ = "mchj", _("MCHJ (Limited liability company)")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="verification_requests")
    business_type = models.CharField(_("Business type"), max_length=8, choices=BusinessType.choices)
    store_name = models.CharField(_("Store name (public)"), max_length=120)
    legal_name = models.CharField(_("Business legal name"), max_length=200)
    stir = models.CharField(_("STIR (INN)"), max_length=14)
    director_name = models.CharField(_("Director / owner full name"), max_length=120)
    certificate = models.FileField(
        _("State registration certificate"), storage=private_storage, upload_to="certificates/%Y/%m/"
    )
    address = models.CharField(_("Registered address"), max_length=255)
    contact_phone = models.CharField(_("Contact phone"), max_length=13, validators=[validate_uz_phone])
    note = models.TextField(_("Additional information"), blank=True, max_length=1000)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    admin_note = models.TextField(_("Reviewer comment"), blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Store verification request")

    def __str__(self):
        return f"{self.legal_name} ({self.stir})"

    @property
    def certificate_is_pdf(self):
        return self.certificate.name.lower().endswith(".pdf")
