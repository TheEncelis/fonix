from django import forms
from django.utils.translation import gettext_lazy as _

from catalog.models import Brand, PhoneModel
from catalog.text import catalog_slug
from core.forms import StyledFormMixin


class RejectForm(StyledFormMixin, forms.Form):
    reason = forms.CharField(
        label=_("Reason shown to the seller"),
        min_length=10,
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class WalletAdjustForm(StyledFormMixin, forms.Form):
    KIND_CHOICES = [("topup", _("Top-up (credit)")), ("adjustment", _("Adjustment (+/−)")), ("refund", _("Refund"))]
    kind = forms.ChoiceField(label=_("Type"), choices=KIND_CHOICES)
    amount = forms.IntegerField(label=_("Amount (UZS)"), help_text=_("Use a negative number to debit."))
    description = forms.CharField(label=_("Note"), max_length=200, required=False,
                                  widget=forms.TextInput(attrs={"placeholder": _("e.g. Payme transfer #48213")}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean(self):
        data = super().clean()
        amount, kind = data.get("amount"), data.get("kind")
        if amount == 0:
            self.add_error("amount", _("Amount cannot be zero."))
        if kind in ("topup", "refund") and amount is not None and amount < 0:
            self.add_error("amount", _("Top-ups and refunds must be positive."))
        if amount is not None and abs(amount) > 100_000_000:
            self.add_error("amount", _("Amount is too large."))
        return data


class BrandForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Brand
        fields = ["name", "logo", "aliases", "is_popular", "is_active", "order"]
        widgets = {"aliases": forms.Textarea(attrs={"rows": 3}),
                   "logo": forms.FileInput(attrs={"accept": ".svg,.png,.webp"})}
        labels = {"order": _("Display order")}

    remove_logo = forms.BooleanField(label=_("Remove the current logo"), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.logo:
            del self.fields["remove_logo"]
        self._style()

    def save(self, commit=True):
        if self.cleaned_data.get("remove_logo") and not self.files.get(self.add_prefix("logo")):
            if self.instance.logo:
                self.instance.logo.delete(save=False)
            self.instance.logo = ""
        return super().save(commit)

    def clean_logo(self):
        """Accept SVG (sanitized) or bitmap logos (re-encoded to PNG)."""
        f = self.cleaned_data.get("logo")
        if not f or not hasattr(f, "content_type"):  # nothing new uploaded
            return f
        if f.size > 500 * 1024:
            raise forms.ValidationError(_("The logo file is too large (max 500 KB)."))
        import io

        from django.core.files.base import ContentFile

        from core.svg_sanitize import UnsafeSVG, sanitize_svg

        stem = catalog_slug(self.cleaned_data.get("name") or "brand") or "brand"
        data = f.read()
        if f.name.lower().endswith(".svg"):
            try:
                return ContentFile(sanitize_svg(data), name=f"{stem}.svg")
            except UnsafeSVG:
                raise forms.ValidationError(_("This SVG file could not be accepted."))
        from PIL import Image, UnidentifiedImageError

        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except (UnidentifiedImageError, OSError):
            raise forms.ValidationError(_("Upload an SVG, PNG or WebP image."))
        buf = io.BytesIO()
        img.convert("RGBA").save(buf, format="PNG", optimize=True)
        return ContentFile(buf.getvalue(), name=f"{stem}.png")


class PhoneModelForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = PhoneModel
        fields = ["brand", "name", "release_year", "memory_options", "aliases", "is_active", "order"]
        widgets = {"aliases": forms.Textarea(attrs={"rows": 2})}
        labels = {"order": _("Display order")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean(self):
        data = super().clean()
        brand, name = data.get("brand"), data.get("name")
        if brand and name:
            dupe = PhoneModel.objects.filter(brand=brand, slug=catalog_slug(name)).exclude(pk=self.instance.pk)
            if dupe.exists():
                self.add_error("name", _("This model already exists for the brand."))
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.slug = catalog_slug(obj.name)
        if commit:
            obj.save()
        return obj
