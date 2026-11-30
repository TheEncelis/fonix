from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.core import signing
from django.core.cache import cache
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from core.forms import StyledFormMixin
from listings.models import Listing

from .forms import EmailChangeForm, LoginForm, ProfileForm, RegisterForm, StoreProfileForm, StoreVerificationForm
from .models import StoreVerificationRequest
from .utils import RESERVED_USERNAMES, USERNAME_RE, read_email_token, send_verification_email, suggest_username

User = get_user_model()


def _safe_next(request, default="core:home"):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return reverse(default)


def register(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        user.language = (request.LANGUAGE_CODE or "uz")[:2]
        user.save(update_fields=["language"])
        login(request, user, backend="accounts.backends.UsernameOrEmailBackend")
        sent = send_verification_email(request, user)
        if sent:
            messages.success(request, _("Welcome to Fonix! We sent a confirmation link to %(email)s.") % {"email": user.email})
        else:
            messages.warning(request, _("Your account is ready, but we could not send the confirmation email. You can resend it from your dashboard."))
        return redirect(_safe_next(request, "accounts:verify_notice"))
    return render(request, "accounts/register.html", {"form": form, "next": request.GET.get("next", "")})


def login_view(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request))
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        lang = (request.LANGUAGE_CODE or "uz")[:2]
        if form.user.language != lang:
            form.user.language = lang
            form.user.save(update_fields=["language"])
        if not form.cleaned_data.get("remember"):
            request.session.set_expiry(0)
        messages.success(request, _("Welcome back, %(name)s!") % {"name": form.user.full_name or form.user.username})
        if form.user.is_staff and not request.POST.get("next"):
            return redirect("studio:dashboard")
        return redirect(_safe_next(request))
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, _("You have signed out."))
    return redirect("core:home")


@require_GET
def username_check(request):
    """AJAX: validate a desired username and suggest one from name/email."""
    username = (request.GET.get("username") or "").strip().lower()
    suggestion = suggest_username(request.GET.get("full_name", ""), request.GET.get("email", ""))
    if not username:
        return JsonResponse({"ok": None, "suggestion": suggestion})
    if not USERNAME_RE.fullmatch(username):
        return JsonResponse({"ok": False, "message": _("3–30 characters: lowercase Latin letters, digits, dots and underscores."), "suggestion": suggestion})
    taken = username in RESERVED_USERNAMES or User.objects.filter(username__iexact=username).exists()
    if taken:
        return JsonResponse({"ok": False, "message": _("This username is already taken."), "suggestion": suggest_username(username)})
    return JsonResponse({"ok": True, "message": _("Username is available."), "suggestion": suggestion})


def verify_email(request, token):
    try:
        user = read_email_token(token)
    except signing.SignatureExpired:
        messages.error(request, _("This confirmation link has expired. Please request a new one."))
        return redirect("accounts:verify_notice" if request.user.is_authenticated else "accounts:login")
    except signing.BadSignature:
        messages.error(request, _("This confirmation link is invalid."))
        return redirect("core:home")
    if not user.email_verified:
        user.mark_email_verified()
    messages.success(request, _("Your email is confirmed. You can now post listings!"))
    if request.user.is_authenticated and request.user.pk == user.pk:
        return redirect("listings:create")
    return redirect("accounts:login")


@login_required
def verify_notice(request):
    return render(request, "accounts/verify_notice.html")


@login_required
@require_POST
def resend_verification(request):
    user = request.user
    if user.email_verified:
        messages.info(request, _("Your email is already confirmed."))
        return redirect("accounts:dashboard")
    key = f"verify-resend:{user.pk}"
    if cache.get(key):
        messages.warning(request, _("Please wait a minute before requesting another email."))
    else:
        cache.set(key, 1, 60)
        if send_verification_email(request, user):
            messages.success(request, _("A new confirmation link was sent to %(email)s.") % {"email": user.email})
        else:
            messages.error(request, _("We could not send the email right now. Please try again later."))
    return redirect(_safe_next(request, "accounts:verify_notice"))


# --------------------------------------------------------------------------
# Account settings
# --------------------------------------------------------------------------
class LocalizedPasswordMixin:
    """Replaces Django's default password labels, help texts and errors with Fonix texts."""

    def _localize_passwords(self):
        self.error_messages = {
            **self.error_messages,
            "password_mismatch": _("The two passwords do not match."),
            "password_incorrect": _("The current password is incorrect. Please enter it again."),
        }
        labels = {
            "old_password": _("Current password"),
            "new_password1": _("New password"),
            "new_password2": _("Confirm new password"),
        }
        for name, label in labels.items():
            if name in self.fields:
                self.fields[name].label = label
                self.fields[name].help_text = ""
        if "new_password1" in self.fields:
            self.fields["new_password1"].help_text = _("At least 8 characters, not only digits.")


class StyledPasswordChangeForm(LocalizedPasswordMixin, StyledFormMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._localize_passwords()
        self._style()


@login_required
def account_settings(request):
    user = request.user
    profile_form = ProfileForm(instance=user, prefix="p")
    email_form = EmailChangeForm(user, prefix="e")
    password_form = StyledPasswordChangeForm(user, prefix="pw")
    action = request.POST.get("action")
    if request.method == "POST":
        if action == "profile":
            profile_form = ProfileForm(request.POST, instance=user, prefix="p")
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, _("Profile updated."))
                return redirect("accounts:settings")
        elif action == "email":
            email_form = EmailChangeForm(user, request.POST, prefix="e")
            if email_form.is_valid():
                user.email = email_form.cleaned_data["email"]
                user.email_verified = False
                user.save(update_fields=["email", "email_verified"])
                send_verification_email(request, user)
                messages.success(request, _("Email changed. Please confirm the new address."))
                return redirect("accounts:settings")
        elif action == "password":
            password_form = StyledPasswordChangeForm(user, request.POST, prefix="pw")
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                messages.success(request, _("Password changed."))
                return redirect("accounts:settings")
    return render(request, "accounts/settings.html", {
        "profile_form": profile_form, "email_form": email_form, "password_form": password_form,
    })


# --------------------------------------------------------------------------
# Dashboard: My listings
# --------------------------------------------------------------------------
@login_required
def dashboard(request):
    qs = request.user.listings.select_related("brand", "phone_model", "region", "district").prefetch_related("images")
    counts = {s: 0 for s, _l in Listing.Status.choices}
    for row in qs.values("status"):
        counts[row["status"]] += 1
    status = request.GET.get("status", "")
    if status in counts:
        qs = qs.filter(status=status)
    qs = qs.order_by("-updated_at")
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    return render(request, "accounts/dashboard.html", {
        "page": page, "counts": counts, "total": sum(counts.values()), "status": status,
        "latest_request": request.user.verification_requests.first(),
    })


# --------------------------------------------------------------------------
# Public seller / store profile
# --------------------------------------------------------------------------
def seller_profile(request, username):
    seller = get_object_or_404(User.objects.select_related("store"), username__iexact=username, is_suspended=False)
    listings = (Listing.objects.public().filter(seller=seller)
                .select_related("brand", "phone_model", "region", "district", "seller")
                .prefetch_related("images").top_first("-published_at"))
    page = Paginator(listings, 12).get_page(request.GET.get("page"))
    store = getattr(seller, "store", None) if seller.is_official else None
    return render(request, "accounts/seller.html", {
        "seller": seller, "store": store, "page": page, "listing_count": listings.count(),
    })


# --------------------------------------------------------------------------
# Official store verification (B2C)
# --------------------------------------------------------------------------
@login_required
def apply_official(request):
    user = request.user
    latest = user.verification_requests.first()
    if user.is_official:
        return redirect("accounts:store_profile")
    if latest and latest.status == StoreVerificationRequest.Status.PENDING:
        return render(request, "accounts/official_apply.html", {"pending": latest})
    form = StoreVerificationForm(request.POST or None, request.FILES or None,
                                 initial={"contact_phone": user.phone, "business_type": "mchj"})
    if request.method == "POST":
        if not user.email_verified:
            messages.error(request, _("Please confirm your email before applying."))
            return redirect("accounts:verify_notice")
        if form.is_valid():
            req = form.save(commit=False)
            req.user = user
            req.save()
            messages.success(request, _("Your application was submitted. Our team usually reviews it within 1–2 business days."))
            return redirect("accounts:apply_official")
    return render(request, "accounts/official_apply.html", {"form": form, "latest": latest})


@login_required
def store_profile_edit(request):
    user = request.user
    if not user.is_official or not hasattr(user, "store"):
        messages.info(request, _("Extended store profiles are available to verified official stores."))
        return redirect("accounts:apply_official")
    form = StoreProfileForm(request.POST or None, instance=user.store)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Store profile saved."))
        return redirect("accounts:store_profile")
    return render(request, "accounts/store_profile.html", {"form": form, "store": user.store})


# --------------------------------------------------------------------------
# Password reset (emails delivered via Resend backend)
# --------------------------------------------------------------------------
class StyledPasswordResetForm(StyledFormMixin, PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = _("Email address")
        self._style()


class StyledSetPasswordForm(LocalizedPasswordMixin, StyledFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._localize_passwords()
        self._style()


password_reset = auth_views.PasswordResetView.as_view(
    template_name="accounts/password_reset.html",
    email_template_name="emails/password_reset.txt",
    html_email_template_name="emails/password_reset.html",
    subject_template_name="emails/password_reset_subject.txt",
    form_class=StyledPasswordResetForm,
    success_url=reverse_lazy("accounts:password_reset_done"),
    extra_email_context={"SITE_URL": settings.SITE_URL},
)
password_reset_done = auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html")
password_reset_confirm = auth_views.PasswordResetConfirmView.as_view(
    template_name="accounts/password_reset_confirm.html",
    form_class=StyledSetPasswordForm,
    success_url=reverse_lazy("accounts:password_reset_complete"),
)
password_reset_complete = auth_views.PasswordResetCompleteView.as_view(template_name="accounts/password_reset_complete.html")
