from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

RAM_CHOICES = [(v, f"{v} GB") for v in (1, 2, 3, 4, 6, 8, 12, 16, 18, 24)]
STORAGE_CHOICES = [(v, f"{v} GB" if v < 1024 else f"{v // 1024} TB") for v in (16, 32, 64, 128, 256, 512, 1024, 2048)]


class Color(models.TextChoices):
    BLACK = "black", _("Black")
    WHITE = "white", _("White")
    SILVER = "silver", _("Silver")
    GRAY = "gray", _("Gray / Graphite")
    GOLD = "gold", _("Gold")
    BLUE = "blue", _("Blue")
    GREEN = "green", _("Green")
    RED = "red", _("Red")
    PURPLE = "purple", _("Purple")
    PINK = "pink", _("Pink")
    YELLOW = "yellow", _("Yellow")
    ORANGE = "orange", _("Orange")
    TITANIUM = "titanium", _("Natural titanium")
    OTHER = "other", _("Other")


COLOR_HEX = {
    "black": "#1f2937", "white": "#f8fafc", "silver": "#cbd5e1", "gray": "#64748b",
    "gold": "#d4a85a", "blue": "#3b82f6", "green": "#22c55e", "red": "#ef4444",
    "purple": "#8b5cf6", "pink": "#f9a8d4", "yellow": "#facc15", "orange": "#f97316",
    "titanium": "#b9b2a6", "other": "#94a3b8",
}


class ListingQuerySet(models.QuerySet):
    def approved(self):
        return self.filter(status=Listing.Status.APPROVED)

    def public(self):
        return self.approved().filter(seller__is_suspended=False)

    def promoted_q(self):
        return Q(is_top_manual=True) | Q(top_until__gt=timezone.now())

    def promoted(self):
        return self.filter(self.promoted_q())

    def with_promotion_flag(self):
        """Annotate `promoted_flag` (1 = in TOP) and `top_rank` (last bump time, TOP listings only)."""
        return self.annotate(
            promoted_flag=models.Case(
                models.When(self.promoted_q(), then=models.Value(1)),
                default=models.Value(0),
                output_field=models.IntegerField(),
            ),
            top_rank=models.Case(
                models.When(self.promoted_q(), then=Coalesce("bumped_at", "published_at")),
                default=None,
                output_field=models.DateTimeField(),
            ),
        )

    def top_first(self, *ordering):
        """TOP listings first (most recently bumped on top), then the given ordering."""
        return self.with_promotion_flag().order_by(
            "-promoted_flag", models.F("top_rank").desc(nulls_last=True), *ordering
        )


class Listing(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending review")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")
        SOLD = "sold", _("Sold")

    class Condition(models.TextChoices):
        NEW = "new", _("New")
        USED = "used", _("Used")

    class ImeiStatus(models.TextChoices):
        REGISTERED = "registered", _("Registered (UzIMEI)")
        NOT_REGISTERED = "not_registered", _("Not registered")
        UNKNOWN = "unknown", _("Not specified")

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="listings")
    brand = models.ForeignKey("catalog.Brand", on_delete=models.PROTECT, related_name="listings")
    phone_model = models.ForeignKey(
        "catalog.PhoneModel", null=True, blank=True, on_delete=models.PROTECT, related_name="listings"
    )
    custom_model = models.CharField(_("Model name (if not in list)"), max_length=80, blank=True)
    title = models.CharField(max_length=160, editable=False)
    slug = models.SlugField(max_length=180, editable=False)

    condition = models.CharField(_("Condition"), max_length=8, choices=Condition.choices, db_index=True)
    ram_gb = models.PositiveSmallIntegerField(_("RAM"), choices=RAM_CHOICES)
    storage_gb = models.PositiveSmallIntegerField(_("Storage"), choices=STORAGE_CHOICES, db_index=True)
    color = models.CharField(_("Color"), max_length=12, choices=Color.choices)
    price = models.PositiveBigIntegerField(_("Price (UZS)"), db_index=True)
    is_negotiable = models.BooleanField(_("Price is negotiable"), default=False)

    battery_health = models.PositiveSmallIntegerField(_("Battery health (%)"), null=True, blank=True)
    has_box = models.BooleanField(_("Box & documents included"), default=False)
    imei_status = models.CharField(
        _("IMEI registration (UzIMEI)"), max_length=16, choices=ImeiStatus.choices, default=ImeiStatus.UNKNOWN
    )
    description = models.TextField(_("Description"), blank=True, max_length=4000)
    telegram = models.CharField(_("Telegram username"), max_length=33, blank=True)

    region = models.ForeignKey("catalog.Region", on_delete=models.PROTECT, related_name="listings")
    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="listings")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    exact_location = models.BooleanField(default=False, help_text="True only for official store pins")

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    rejection_reason = models.TextField(_("Rejection reason"), blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)

    is_top_manual = models.BooleanField(_("Top (set by admin)"), default=False)
    top_until = models.DateTimeField(null=True, blank=True, db_index=True)
    bumped_at = models.DateTimeField(
        null=True, blank=True, db_index=True,
        help_text="Last time the listing was moved to the first position in TOP",
    )

    views_count = models.PositiveIntegerField(default=0)
    contact_views = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [models.Index(fields=["status", "-published_at"])]
        verbose_name = _("Listing")

    def __str__(self):
        return self.title

    # ---- derived values -------------------------------------------------
    @property
    def model_name(self) -> str:
        return self.phone_model.name if self.phone_model_id else self.custom_model

    @property
    def memory_label(self) -> str:
        storage = f"{self.storage_gb // 1024} TB" if self.storage_gb >= 1024 else f"{self.storage_gb}"
        return f"{self.ram_gb}/{storage} GB" if self.storage_gb < 1024 else f"{self.ram_gb} GB / {storage}"

    @property
    def is_promoted(self) -> bool:
        return self.is_top_manual or bool(self.top_until and self.top_until > timezone.now())

    # ---- TOP bump ("Ko‘tarish" / "Поднять") -------------------------------
    @property
    def next_bump_at(self):
        if not self.bumped_at:
            return None
        return self.bumped_at + timedelta(hours=settings.TOP_BUMP_COOLDOWN_HOURS)

    @property
    def can_bump(self) -> bool:
        if self.status != self.Status.APPROVED or not self.is_promoted:
            return False
        return self.next_bump_at is None or timezone.now() >= self.next_bump_at

    def bump(self):
        self.bumped_at = timezone.now()
        Listing.objects.filter(pk=self.pk).update(bumped_at=self.bumped_at)

    @property
    def is_public(self) -> bool:
        return self.status == self.Status.APPROVED and not self.seller.is_suspended

    @property
    def cover(self):
        images = list(self.images.all())
        return images[0] if images else None

    @property
    def color_hex(self):
        return COLOR_HEX.get(self.color, "#94a3b8")

    @property
    def telegram_url(self):
        handle = (self.telegram or self.seller.telegram or "").lstrip("@")
        return f"https://t.me/{handle}" if handle else ""

    def build_title(self) -> str:
        model = self.model_name or ""
        brand = self.brand.name
        if model.lower().startswith(brand.lower()):
            brand = ""
        return " ".join(p for p in [brand, model, self.memory_label] if p).strip()

    def save(self, *args, **kwargs):
        self.title = self.build_title()[:160]
        self.slug = slugify(self.title.replace("/", " ").replace("+", " plus "))[:180] or "phone"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("listings:detail", args=[self.pk, self.slug])

    # ---- moderation lifecycle -------------------------------------------
    def approve(self, moderator):
        self.status = self.Status.APPROVED
        self.rejection_reason = ""
        self.moderated_by = moderator
        self.moderated_at = timezone.now()
        if not self.published_at:
            self.published_at = timezone.now()
        self.save()

    def reject(self, moderator, reason: str):
        self.status = self.Status.REJECTED
        self.rejection_reason = reason.strip()
        self.moderated_by = moderator
        self.moderated_at = timezone.now()
        self.save()

    def resubmit(self):
        self.status = self.Status.PENDING
        self.submitted_at = timezone.now()
        self.save()


def listing_image_path(instance, filename):
    return f"listings/{timezone.now():%Y/%m}/{filename}"


class ListingImage(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=listing_image_path, width_field="width", height_field="height")
    thumbnail = models.ImageField(upload_to=listing_image_path)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def delete(self, *args, **kwargs):
        storage_files = [(self.image.storage, self.image.name), (self.thumbnail.storage, self.thumbnail.name)]
        super().delete(*args, **kwargs)
        for storage, name in storage_files:
            if name:
                storage.delete(name)


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="favorited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "listing")]
        ordering = ["-created_at"]
