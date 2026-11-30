from django import forms
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from catalog.models import Region
from core.forms import StyledFormMixin

from .models import StoreProfile, StoreVerificationRequest
from .utils import RESERVED_USERNAMES, USERNAME_RE, suggest_username
from .validators import normalize_telegram, normalize_uz_phone, validate_stir, validate_uz_phone

User = get_user_model()

class RegisterForm(StyledFormMixin, forms.Form):
    full_name = forms.CharField(label=_("Full name"), max_length=120,
                                widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": _("e.g. Aziz Karimov")}))
    username = forms.CharField(label=_("Username"), max_length=30, required=False,
                               widget=forms.TextInput(attrs={"autocomplete": "username", "spellcheck": "false"}))
    email = forms.EmailField(label=_("Email address"),
                             widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "name@example.com"}))
    phone = forms.CharField(label=_("Phone number"), max_length=20,
                            widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "+998 90 123-45-67"}))
    password = forms.CharField(label=_("Password"), strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    accept_terms = forms.BooleanField(label=_("I accept the Terms of Use and Privacy Policy"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("An account with this email already exists."))
        return email

    def clean_phone(self):
        phone = normalize_uz_phone(self.cleaned_data["phone"])
        validate_uz_phone(phone)
        return phone

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip().lower()
        username = username.split("@")[0]  # an autofilled e-mail is never used as a username
        if not username:
            return ""
        if not USERNAME_RE.fullmatch(username):
            raise ValidationError(_("3–30 characters: lowercase Latin letters, digits, dots and underscores."))
        if username in RESERVED_USERNAMES or User.objects.filter(username__iexact=username).exists():
            raise ValidationError(_("This username is already taken."))
        return username

    def clean(self):
        data = super().clean()
        if not self.errors and not data.get("username"):
            data["username"] = suggest_username(data.get("full_name", ""), data.get("email", ""))
        password = data.get("password")
        if password:
            probe = User(username=data.get("username") or "", email=data.get("email") or "",
                         full_name=data.get("full_name") or "")
            try:
                password_validation.validate_password(password, probe)
            except ValidationError as exc:
                self.add_error("password", exc)
        return data

    def save(self):
        d = self.cleaned_data
        user = User(username=d["username"], email=d["email"], full_name=d["full_name"].strip(), phone=d["phone"])
        parts = d["full_name"].split()
        user.first_name = parts[0][:150] if parts else ""
        user.last_name = " ".join(parts[1:])[:150]
        user.set_password(d["password"])
        user.save()
        return user


class LoginForm(StyledFormMixin, forms.Form):
    login = forms.CharField(label=_("Username or email"),
                            widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}))
    password = forms.CharField(label=_("Password"), strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    remember = forms.BooleanField(label=_("Keep me signed in"), required=False, initial=True)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)
        self._style()

    def clean(self):
        data = super().clean()
        login, password = data.get("login"), data.get("password")
        if login and password:
            self.user = authenticate(self.request, username=login, password=password)
            if self.user is None:
                raise ValidationError(_("Incorrect username/email or password."))
            if self.user.is_suspended:
                reason = self.user.suspension_reason
                msg = _("This account has been suspended.")
                raise ValidationError(f"{msg} {reason}".strip())
        return data


class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone", "telegram"]
        widgets = {
            "phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "+998 90 123-45-67"}),
            "telegram": forms.TextInput(attrs={"placeholder": "username"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["telegram"].help_text = _("Optional. Buyers will see a t.me/ link.")
        self._style()

    def clean_phone(self):
        phone = normalize_uz_phone(self.cleaned_data["phone"])
        validate_uz_phone(phone)
        return phone

    def clean_telegram(self):
        return normalize_telegram(self.cleaned_data.get("telegram"))


class EmailChangeForm(StyledFormMixin, forms.Form):
    email = forms.EmailField(label=_("New email address"))

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self._style()

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise ValidationError(_("An account with this email already exists."))
        return email


ALLOWED_CERT_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic")


class StoreVerificationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = StoreVerificationRequest
        fields = ["business_type", "store_name", "legal_name", "stir", "director_name",
                  "address", "contact_phone", "certificate", "note"]
        widgets = {
            "business_type": forms.RadioSelect(attrs={"class": "peer sr-only"}),
            "stir": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "301234567"}),
            "contact_phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "+998 71 200-00-00"}),
            "legal_name": forms.TextInput(attrs={"placeholder": _("e.g. “Mobile Line Trade” MChJ")}),
            "note": forms.Textarea(attrs={"rows": 3}),
            "certificate": forms.FileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png,.webp,.heic"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["certificate"].help_text = _("PDF, JPG or PNG, up to 10 MB.")
        self.fields["stir"].help_text = _("9-digit taxpayer identification number (STIR / INN).")
        self._style()

    def clean_contact_phone(self):
        phone = normalize_uz_phone(self.cleaned_data["contact_phone"])
        validate_uz_phone(phone)
        return phone

    def clean_certificate(self):
        f = self.cleaned_data["certificate"]
        if not f.name.lower().endswith(ALLOWED_CERT_EXT):
            raise ValidationError(_("Upload a PDF, JPG, PNG or WebP file."))
        if f.size > 10 * 1024 * 1024:
            raise ValidationError(_("The file is too large (max 10 MB)."))
        return f

    def clean(self):
        data = super().clean()
        if data.get("stir") and data.get("business_type"):
            try:
                data["stir"] = validate_stir(data["stir"], data["business_type"])
            except ValidationError as exc:
                self.add_error("stir", exc)
        return data


class StoreProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = StoreProfile
        fields = ["store_name", "description", "region", "address", "latitude", "longitude",
                  "working_hours", "website", "telegram", "instagram"]
        widgets = {
            "latitude": forms.HiddenInput,
            "longitude": forms.HiddenInput,
            "working_hours": forms.TextInput(attrs={"placeholder": _("Mon–Sat 09:00–20:00")}),
            "telegram": forms.TextInput(attrs={"placeholder": "mystore_uz"}),
            "instagram": forms.TextInput(attrs={"placeholder": "mystore.uz"}),
            "website": forms.URLInput(attrs={"placeholder": "https://"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["region"].queryset = Region.objects.all()
        self.fields["region"].empty_label = _("Select region")
        self._style()

    def clean_telegram(self):
        return normalize_telegram(self.cleaned_data.get("telegram"))

    def clean_instagram(self):
        value = (self.cleaned_data.get("instagram") or "").strip()
        value = value.replace("https://", "").replace("www.", "").replace("instagram.com/", "")
        return value.lstrip("@").strip("/")
