import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

# Mobile + fixed operator codes currently used in Uzbekistan (+998 XX ...)
UZ_OPERATOR_CODES = {
    "20", "33", "50", "55", "61", "62", "65", "66", "67", "69", "70", "71", "72", "73",
    "74", "75", "76", "77", "78", "79", "88", "90", "91", "93", "94", "95", "97", "98", "99",
}

TELEGRAM_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")


def normalize_uz_phone(value: str) -> str:
    """Return a phone number in canonical ``+998XXXXXXXXX`` form (best effort)."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    return (value or "").strip()


def validate_uz_phone(value: str):
    if not re.fullmatch(r"\+998\d{9}", value or ""):
        raise ValidationError(
            _("Enter a valid Uzbekistan phone number in the format +998 XX XXX-XX-XX."),
            code="invalid_phone",
        )
    if value[4:6] not in UZ_OPERATOR_CODES:
        raise ValidationError(_("Unknown operator code. Please check the number."), code="invalid_operator")


def format_uz_phone(value: str) -> str:
    if value and re.fullmatch(r"\+998\d{9}", value):
        d = value[4:]
        return f"+998 {d[:2]} {d[2:5]}-{d[5:7]}-{d[7:]}"
    return value or ""


def normalize_telegram(value: str) -> str:
    value = (value or "").strip()
    value = re.sub(r"^(https?://)?(t\.me|telegram\.me)/", "", value, flags=re.I)
    return value.lstrip("@").strip("/")


def validate_telegram_username(value: str):
    if value and not TELEGRAM_RE.fullmatch(value):
        raise ValidationError(
            _("Telegram username must be 5–32 characters: letters, digits and underscores."),
            code="invalid_telegram",
        )


def validate_stir(value: str, business_type: str):
    """STIR (INN) is 9 digits. Legal entities (MCHJ) start with 2 or 3.
    Individual entrepreneurs (YATT) may use a 9-digit STIR or a 14-digit JShShIR (PINFL)."""
    digits = re.sub(r"\D", "", value or "")
    if business_type == "mchj":
        if not re.fullmatch(r"[23]\d{8}", digits):
            raise ValidationError(_("A company STIR must contain 9 digits and start with 2 or 3."))
    else:
        if not (re.fullmatch(r"\d{9}", digits) or re.fullmatch(r"[3-6]\d{13}", digits)):
            raise ValidationError(_("Enter a 9-digit STIR or a 14-digit JShShIR (PINFL)."))
    return digits
