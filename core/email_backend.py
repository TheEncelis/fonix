"""Django email backend that delivers mail through the Resend HTTP API.

Using a backend (rather than calling Resend ad hoc) means every Django email
feature — verification links, password reset, moderation notifications —
goes through the same, swappable transport.
"""

import logging

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger("fonix.email")

RESEND_ENDPOINT = "https://api.resend.com/emails"


class ResendEmailBackend(BaseEmailBackend):
    def __init__(self, fail_silently=False, **kwargs):
        super().__init__(fail_silently=fail_silently, **kwargs)
        self.api_key = settings.RESEND_API_KEY
        self.timeout = getattr(settings, "EMAIL_TIMEOUT", 15)
        self.session = None

    def open(self):
        if self.session is None:
            self.session = requests.Session()
            self.session.headers.update(
                {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            )
        return True

    def close(self):
        if self.session is not None:
            self.session.close()
            self.session = None

    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        self.open()
        sent = 0
        try:
            for message in email_messages:
                if self._send(message):
                    sent += 1
        finally:
            self.close()
        return sent

    def _send(self, message) -> bool:
        payload = {
            "from": message.from_email or settings.DEFAULT_FROM_EMAIL,
            "to": list(message.to),
            "subject": message.subject,
            "text": message.body,
        }
        if message.cc:
            payload["cc"] = list(message.cc)
        if message.bcc:
            payload["bcc"] = list(message.bcc)
        if message.reply_to:
            payload["reply_to"] = list(message.reply_to)
        for alternative in getattr(message, "alternatives", []) or []:
            content, mimetype = alternative[0], alternative[1]
            if mimetype == "text/html":
                payload["html"] = content
        try:
            response = self.session.post(RESEND_ENDPOINT, json=payload, timeout=self.timeout)
            if response.status_code >= 400:
                logger.error("Resend rejected email to %s: %s %s", payload["to"], response.status_code, response.text[:300])
                if not self.fail_silently:
                    raise RuntimeError(f"Resend error {response.status_code}")
                return False
            return True
        except requests.RequestException as exc:
            logger.error("Resend request failed: %s", exc)
            if not self.fail_silently:
                raise
            return False
