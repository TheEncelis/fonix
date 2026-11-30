from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.utils.translation import gettext as _


class SuspendedUserMiddleware:
    """Signs out suspended accounts on their next request and explains why."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.is_suspended:
            reason = user.suspension_reason
            logout(request)
            msg = _("Your account has been suspended.")
            if reason:
                msg = f"{msg} {_('Reason')}: {reason}"
            messages.error(request, msg)
            return redirect("accounts:login")
        return self.get_response(request)
