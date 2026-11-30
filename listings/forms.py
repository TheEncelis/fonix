import hashlib
from decimal import Decimal

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from accounts.validators import normalize_telegram, validate_telegram_username
from catalog.models import Brand, District, PhoneModel, Region
from core.forms import StyledFormMixin
from core.images import validate_upload

from .models import Listing

MIN_PRICE = 100_000
MAX_PRICE = 1_000_000_000
APPROX_MAX_DISTANCE_DEG = Decimal("0.35")  # ~35 km: a C2C point must stay near its district


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/*,.heic,.heif", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(d, initial) for d in data if d]
        return [single(data, initial)] if data else []


class ListingForm(StyledFormMixin, forms.ModelForm):
    photos = MultipleFileField(label=_("Photos"), required=False)
    remove_images = forms.CharField(required=False, widget=forms.HiddenInput)
    cover_image = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Listing
        fields = [
            "brand", "phone_model", "custom_model", "condition", "ram_gb", "storage_gb", "color",
            "price", "is_negotiable", "battery_health", "has_box", "imei_status", "description",
            "telegram", "region", "district", "latitude", "longitude",
        ]
        widgets = {
            "condition": forms.RadioSelect,
            "brand": forms.HiddenInput,
            "phone_model": forms.HiddenInput,
            "region": forms.HiddenInput,
            "district": forms.HiddenInput,
            "latitude": forms.HiddenInput,
            "longitude": forms.HiddenInput,
            "price": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "5 500 000", "data-price-input": ""}),
            "battery_health": forms.NumberInput(attrs={"min": 1, "max": 100, "placeholder": "92"}),
            "description": forms.Textarea(attrs={"rows": 6, "maxlength": 4000}),
            "telegram": forms.TextInput(attrs={"placeholder": "username"}),
            "custom_model": forms.TextInput(attrs={"placeholder": _("e.g. Galaxy M55")}),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["phone_model"].required = False
        self.fields["phone_model"].queryset = PhoneModel.objects.filter(is_active=True)
        self.fields["brand"].queryset = Brand.objects.filter(is_active=True)
        self.fields["region"].queryset = Region.objects.all()
        self.fields["district"].queryset = District.objects.all()
        self.fields["ram_gb"].choices = [("", _("RAM"))] + list(self.fields["ram_gb"].choices)[1:]
        self.fields["storage_gb"].choices = [("", _("Storage"))] + list(self.fields["storage_gb"].choices)[1:]
        self.fields["color"].choices = [("", _("Select color"))] + list(self.fields["color"].choices)[1:]
        self.fields["imei_status"].choices = list(Listing.ImeiStatus.choices)
        self.fields["price"] = forms.CharField(label=_("Price (UZS)"), widget=self.fields["price"].widget)
        if user and not self.instance.pk:
            self.initial.setdefault("telegram", user.telegram)
        self._style()

    # ---- field cleaners --------------------------------------------------
    def clean_price(self):
        raw = "".join(ch for ch in str(self.cleaned_data.get("price", "")) if ch.isdigit())
        if not raw:
            raise ValidationError(_("Enter the price in UZS."))
        price = int(raw)
        if price < MIN_PRICE:
            raise ValidationError(_("The price looks too low. Enter the full amount in UZS (e.g. 5 500 000)."))
        if price > MAX_PRICE:
            raise ValidationError(_("The price looks too high. Please check it."))
        return price

    def clean_battery_health(self):
        value = self.cleaned_data.get("battery_health")
        if value is not None and not 1 <= value <= 100:
            raise ValidationError(_("Battery health must be between 1 and 100%."))
        return value

    def clean_telegram(self):
        value = normalize_telegram(self.cleaned_data.get("telegram"))
        validate_telegram_username(value)
        return value

    def clean_custom_model(self):
        return " ".join((self.cleaned_data.get("custom_model") or "").split())[:80]

    def clean(self):
        data = super().clean()
        brand, model = data.get("brand"), data.get("phone_model")
        if brand and model and model.brand_id != brand.pk:
            self.add_error("phone_model", _("This model does not belong to the selected brand."))
        if brand and not model and not data.get("custom_model"):
            self.add_error("phone_model", _("Select a model or choose “Other” and type its name."))
        if model:
            data["custom_model"] = ""
        if data.get("condition") == Listing.Condition.NEW:
            data["battery_health"] = data.get("battery_health") or 100

        region, district = data.get("region"), data.get("district")
        if region and district and district.region_id != region.pk:
            self.add_error("district", _("Select a district in the chosen region."))
        if not region:
            self.add_error("region", _("Select a region."))
        if not district:
            self.add_error("district", _("Select a district."))

        # Photos: existing - removed + new must be between 1 and LISTING_MAX_PHOTOS
        new_photos = data.get("photos") or []
        for f in new_photos:
            try:
                validate_upload(f)
            except ValidationError as exc:
                self.add_error("photos", exc)
        removed = self.removed_image_ids()
        existing = self.instance.images.exclude(pk__in=removed).count() if self.instance.pk else 0
        total = existing + len(new_photos)
        if total < 1:
            self.add_error("photos", _("Add at least one photo of the phone."))
        if total > settings.LISTING_MAX_PHOTOS:
            self.add_error("photos", _("You can upload up to %(n)s photos.") % {"n": settings.LISTING_MAX_PHOTOS})
        return data

    def removed_image_ids(self) -> list[int]:
        raw = self.data.get(self.add_prefix("remove_images"), "") if self.is_bound else ""
        return [int(x) for x in str(raw).split(",") if x.strip().isdigit()]

    # ---- location privacy -----------------------------------------------
    def apply_location(self, listing):
        """Official stores may set an exact pin. Individuals get a coarse point near
        their district which is later displayed as a ~500 m area circle."""
        district = listing.district
        is_official = bool(self.user and self.user.is_official)
        lat, lng = self.cleaned_data.get("latitude"), self.cleaned_data.get("longitude")
        if is_official:
            store = getattr(self.user, "store", None)
            if (lat is None or lng is None) and store and store.has_location:
                lat, lng = store.latitude, store.longitude
            listing.exact_location = lat is not None and lng is not None
        else:
            listing.exact_location = False
            if lat is not None and lng is not None and district:
                far = abs(lat - district.latitude) > APPROX_MAX_DISTANCE_DEG or abs(lng - district.longitude) > APPROX_MAX_DISTANCE_DEG
                if far:
                    lat, lng = None, None
            if lat is None or lng is None:
                lat, lng = district.latitude, district.longitude
            # round to ~100 m and add a stable per-seller offset (<= ~250 m)
            seed = int(hashlib.sha256(f"{self.user.pk if self.user else 0}-{district.pk}".encode()).hexdigest()[:8], 16)
            dlat = Decimal((seed % 400) - 200) / Decimal(100000)
            dlng = Decimal(((seed // 400) % 400) - 200) / Decimal(100000)
            lat = (Decimal(str(lat)) + dlat).quantize(Decimal("0.001"))
            lng = (Decimal(str(lng)) + dlng).quantize(Decimal("0.001"))
        listing.latitude, listing.longitude = lat, lng


class PromotionForm(forms.Form):
    days = forms.TypedChoiceField(coerce=int, choices=[(t["days"], t["days"]) for t in settings.PROMOTION_TIERS],
                                  widget=forms.RadioSelect)
