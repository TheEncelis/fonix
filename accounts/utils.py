import logging
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.urls import reverse
from django.utils.translation import gettext as _

from catalog.text import transliterate
from core.mail import send_templated_email

logger = logging.getLogger("fonix.accounts")

EMAIL_SALT = "fonix.email-verification"
USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")
RESERVED_USERNAMES = {"admin", "studio", "fonix", "support", "help", "api", "root", "fonix_tech", "moderator"}


def slugify_username(text: str) -> str:
    text = transliterate((text or "").lower())
    text = text.replace("‘", "").replace("’", "").replace("'", "").replace("ʻ", "")
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    text = re.sub(r"_+", "_", text)
    return text[:24]


def suggest_username(full_name: str = "", email: str = "") -> str:
    User = get_user_model()
    base = slugify_username(full_name) or slugify_username((email or "").split("@")[0]) or "user"
    if len(base) < 3:
        base = f"{base}_uz"
    candidate, n = base, 1
    while User.objects.filter(username__iexact=candidate).exists() or candidate in RESERVED_USERNAMES:
        n += 1
        candidate = f"{base[:24]}{n}"
    return candidate


def make_email_token(user) -> str:
    return signing.dumps({"uid": user.pk, "email": user.email}, salt=EMAIL_SALT)


def read_email_token(token: str):
    data = signing.loads(token, salt=EMAIL_SALT, max_age=settings.EMAIL_VERIFICATION_MAX_AGE)
    User = get_user_model()
    user = User.objects.filter(pk=data.get("uid")).first()
    if user is None or user.email.lower() != str(data.get("email", "")).lower():
        raise signing.BadSignature("mismatch")
    return user


def send_verification_email(request, user) -> bool:
    token = make_email_token(user)
    link = request.build_absolute_uri(reverse("accounts:verify_email", args=[token]))
    if settings.DEBUG:
        logger.info("Email verification link for %s: %s", user.email, link)
    return send_templated_email(
        to=user.email,
        subject=_("Confirm your email on Fonix"),
        template="verify_email",
        context={"user": user, "link": link},
    )
