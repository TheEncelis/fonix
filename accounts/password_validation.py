"""Password validators with Fonix's own (fully translated) messages.

Django's built-in validators are reused for the actual checks; only the
user-facing texts are replaced, because Django's Uzbek catalog does not cover them.
"""

from django.contrib.auth import password_validation as dj
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class MinimumLengthValidator(dj.MinimumLengthValidator):
    def validate(self, password, user=None):
        if len(password) < self.min_length:
            raise ValidationError(
                _("The password must contain at least %(n)s characters.") % {"n": self.min_length},
                code="password_too_short",
            )

    def get_help_text(self):
        return _("The password must contain at least %(n)s characters.") % {"n": self.min_length}


class UserAttributeSimilarityValidator(dj.UserAttributeSimilarityValidator):
    def validate(self, password, user=None):
        try:
            super().validate(password, user)
        except ValidationError:
            raise ValidationError(_("The password is too similar to your personal information."),
                                  code="password_too_similar")

    def get_help_text(self):
        return _("The password must not resemble your name, username or email.")


class CommonPasswordValidator(dj.CommonPasswordValidator):
    def validate(self, password, user=None):
        try:
            super().validate(password, user)
        except ValidationError:
            raise ValidationError(_("This password is too common. Choose a more secure one."),
                                  code="password_too_common")

    def get_help_text(self):
        return _("The password must not be a commonly used one.")


class NumericPasswordValidator(dj.NumericPasswordValidator):
    def validate(self, password, user=None):
        if password.isdigit():
            raise ValidationError(_("The password cannot consist of digits only."), code="password_entirely_numeric")

    def get_help_text(self):
        return _("The password cannot consist of digits only.")
