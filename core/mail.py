import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import translation
from django.utils.html import strip_tags

logger = logging.getLogger("fonix.email")


def send_templated_email(to: str, subject: str, template: str, context: dict, language: str | None = None) -> bool:
    """Render ``templates/emails/<template>.html`` and send it. Returns True on success."""
    lang = language or translation.get_language() or settings.LANGUAGE_CODE
    with translation.override(lang):
        ctx = {"SITE_URL": settings.SITE_URL, "SITE_NAME": "Fonix", **context}
        html = render_to_string(f"emails/{template}.html", ctx)
        text = strip_tags(html)
        text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        message = EmailMultiAlternatives(subject=str(subject), body=text, to=[to])
        message.attach_alternative(html, "text/html")
    try:
        message.send(fail_silently=False)
        return True
    except Exception as exc:  # network / provider errors must never break a request
        logger.error("Email '%s' to %s failed: %s", template, to, exc)
        return False
