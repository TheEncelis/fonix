"""Fonix Admin Studio — the operational back office (replaces Django admin).

Scope is intentionally narrow: moderation, users & wallets, store verification
and the phone catalog. Every state-changing action is a POST protected by CSRF
and restricted to staff accounts.
"""

import mimetypes
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.models import StoreProfile, StoreVerificationRequest
from catalog.models import Brand, PhoneModel
from catalog.search import resolve_query
from core.mail import send_templated_email
from listings.models import Listing
from wallet.services import InsufficientFunds, adjust_balance

from .forms import BrandForm, PhoneModelForm, RejectForm, WalletAdjustForm

User = get_user_model()


def staff_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            raise Http404
        return view(request, *args, **kwargs)

    return wrapper


def _back(request, fallback):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect(fallback)


def _notify(user, subject, template, context):
    send_templated_email(user.email, subject, template, {"user": user, **context}, language=user.language)


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@staff_required
def dashboard(request):
    counts = {
        "pending_listings": Listing.objects.filter(status=Listing.Status.PENDING).count(),
        "pending_verifications": StoreVerificationRequest.objects.filter(status="pending").count(),
        "approved_listings": Listing.objects.filter(status=Listing.Status.APPROVED).count(),
        "rejected_listings": Listing.objects.filter(status=Listing.Status.REJECTED).count(),
        "users": User.objects.count(),
        "banned": User.objects.filter(upload_banned=True).count(),
        "unmapped": Listing.objects.filter(phone_model__isnull=True).exclude(status=Listing.Status.SOLD).count(),
    }
    pending = (Listing.objects.filter(status=Listing.Status.PENDING).select_related("seller", "brand", "phone_model")
               .prefetch_related("images").order_by("submitted_at")[:6])
    verifications = StoreVerificationRequest.objects.filter(status="pending").select_related("user")[:5]
    return render(request, "studio/dashboard.html", {"counts": counts, "pending": pending, "verifications": verifications})


# --------------------------------------------------------------------------
# Listings moderation queue
# --------------------------------------------------------------------------
@staff_required
def listings(request):
    status = request.GET.get("status", "pending")
    qs = Listing.objects.select_related("seller", "brand", "phone_model", "region", "district").prefetch_related("images")
    if status in Listing.Status.values:
        qs = qs.filter(status=status)
    q = (request.GET.get("q") or "").strip()
    if q:
        cond = Q(title__icontains=q) | Q(seller__username__icontains=q) | Q(seller__email__icontains=q) | Q(custom_model__icontains=q)
        if q.lstrip("#").isdigit():
            cond |= Q(pk=int(q.lstrip("#")))
        qs = qs.filter(cond)
    if request.GET.get("top") == "1":
        qs = qs.filter(Q(is_top_manual=True) | Q(top_until__gt=timezone.now()))
    if request.GET.get("official") == "1":
        qs = qs.filter(seller__is_official=True)
    if request.GET.get("unmapped") == "1":
        qs = qs.filter(phone_model__isnull=True)
    qs = qs.order_by("submitted_at" if status == "pending" else "-updated_at")
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    status_counts = dict(Listing.objects.values_list("status").annotate(n=Count("id")))
    return render(request, "studio/listings.html", {
        "page": page, "status": status, "q": q, "status_counts": status_counts,
        "statuses": Listing.Status.choices, "reject_form": RejectForm(),
    })


@staff_required
def listing_review(request, pk):
    listing = get_object_or_404(
        Listing.objects.select_related("seller", "brand", "phone_model", "region", "district", "moderated_by"), pk=pk
    )
    seller_stats = Listing.objects.filter(seller=listing.seller).values("status").annotate(n=Count("id"))
    models_for_brand = PhoneModel.objects.filter(brand=listing.brand, is_active=True) if not listing.phone_model_id else None
    next_pending = (Listing.objects.filter(status=Listing.Status.PENDING, submitted_at__gt=listing.submitted_at)
                    .exclude(pk=listing.pk).order_by("submitted_at").first())
    return render(request, "studio/listing_review.html", {
        "listing": listing, "images": list(listing.images.all()), "reject_form": RejectForm(),
        "seller_stats": {r["status"]: r["n"] for r in seller_stats}, "models_for_brand": models_for_brand,
        "next_pending": next_pending,
    })


@staff_required
@require_POST
def listing_action(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("seller"), pk=pk)
    action = request.POST.get("action")
    if action == "approve":
        listing.approve(request.user)
        _notify(listing.seller, _("Your listing is live on Fonix"), "listing_approved", {"listing": listing})
        messages.success(request, _("Listing #%(id)s approved.") % {"id": listing.pk})
        if request.POST.get("go_next"):
            nxt = Listing.objects.filter(status=Listing.Status.PENDING).order_by("submitted_at").first()
            if nxt:
                return redirect("studio:listing_review", pk=nxt.pk)
            return redirect("studio:listings")
    elif action == "reject":
        form = RejectForm(request.POST)
        if not form.is_valid():
            messages.error(request, _("Please enter a rejection reason (at least 10 characters)."))
            return redirect("studio:listing_review", pk=pk)
        listing.reject(request.user, form.cleaned_data["reason"])
        _notify(listing.seller, _("Your listing needs changes"), "listing_rejected", {"listing": listing})
        messages.success(request, _("Listing #%(id)s rejected. The seller will see your message.") % {"id": listing.pk})
    elif action == "toggle_top":
        listing.is_top_manual = not listing.is_top_manual
        if listing.is_top_manual:
            listing.bumped_at = timezone.now()
        listing.save(update_fields=["is_top_manual", "bumped_at", "updated_at"])
        messages.success(request, _("TOP placement enabled.") if listing.is_top_manual else _("TOP placement removed."))
    elif action == "clear_paid_top":
        listing.top_until = None
        listing.save(update_fields=["top_until", "updated_at"])
        messages.success(request, _("Paid TOP period cleared."))
    elif action == "map_model":
        model = PhoneModel.objects.filter(pk=request.POST.get("phone_model"), brand=listing.brand).first()
        if model:
            listing.phone_model = model
            listing.custom_model = ""
            listing.save()
            messages.success(request, _("Listing linked to catalog model %(m)s.") % {"m": model.full_name})
    elif action == "delete":
        for img in listing.images.all():
            img.delete()
        listing.delete()
        messages.success(request, _("Listing deleted."))
        return redirect("studio:listings")
    return _back(request, reverse("studio:listing_review", args=[pk]))


@staff_required
@require_POST
def listings_bulk(request):
    ids = [int(i) for i in request.POST.getlist("ids") if i.isdigit()]
    action = request.POST.get("action")
    qs = Listing.objects.filter(pk__in=ids).select_related("seller")
    n = 0
    if action == "approve":
        for listing in qs.exclude(status=Listing.Status.APPROVED):
            listing.approve(request.user)
            _notify(listing.seller, _("Your listing is live on Fonix"), "listing_approved", {"listing": listing})
            n += 1
        messages.success(request, _("%(n)s listings approved.") % {"n": n})
    elif action == "delete":
        for listing in qs:
            for img in listing.images.all():
                img.delete()
            listing.delete()
            n += 1
        messages.success(request, _("%(n)s listings deleted.") % {"n": n})
    return _back(request, "studio:listings")


# --------------------------------------------------------------------------
# Users & wallets
# --------------------------------------------------------------------------
@staff_required
def users(request):
    qs = User.objects.annotate(n_listings=Count("listings")).order_by("-date_joined")
    q = (request.GET.get("q") or "").strip()
    if q:
        cond = Q(username__icontains=q) | Q(email__icontains=q) | Q(full_name__icontains=q) | Q(phone__icontains=q.replace(" ", ""))
        if q.isdigit():
            cond |= Q(pk=int(q))
        qs = qs.filter(cond)
    f = request.GET.get("filter", "")
    filters = {
        "unverified": Q(email_verified=False), "verified": Q(email_verified=True), "official": Q(is_official=True),
        "banned": Q(upload_banned=True), "suspended": Q(is_suspended=True), "staff": Q(is_staff=True),
        "balance": Q(balance__gt=0),
    }
    if f in filters:
        qs = qs.filter(filters[f])
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "studio/users.html", {"page": page, "q": q, "filter": f})


@staff_required
def user_detail(request, pk):
    member = get_object_or_404(User.objects.select_related("store"), pk=pk)
    wallet_form = WalletAdjustForm()
    if request.method == "POST":
        wallet_form = WalletAdjustForm(request.POST)
        if wallet_form.is_valid():
            d = wallet_form.cleaned_data
            try:
                adjust_balance(member, d["amount"], d["kind"], d["description"] or _("Manual operation via Admin Studio"),
                               created_by=request.user)
                messages.success(request, _("Balance updated. New balance: %(b)s UZS") % {"b": f"{member.balance:,}".replace(",", " ")})
                return redirect("studio:user_detail", pk=pk)
            except InsufficientFunds:
                wallet_form.add_error("amount", _("The balance cannot go below zero."))
    listings_qs = member.listings.select_related("brand", "phone_model").order_by("-updated_at")[:20]
    return render(request, "studio/user_detail.html", {
        "member": member, "wallet_form": wallet_form, "transactions": member.transactions.select_related("created_by")[:20],
        "member_listings": listings_qs, "requests": member.verification_requests.all()[:5],
    })


@staff_required
@require_POST
def user_action(request, pk):
    member = get_object_or_404(User, pk=pk)
    action = request.POST.get("action")
    reason = (request.POST.get("reason") or "").strip()[:255]
    if member.is_superuser and action in {"ban", "suspend"}:
        messages.error(request, _("Superuser accounts cannot be restricted."))
        return redirect("studio:user_detail", pk=pk)
    if action == "ban":
        member.upload_banned, member.upload_ban_reason = True, reason
        member.save(update_fields=["upload_banned", "upload_ban_reason"])
        messages.success(request, _("Uploads blocked for @%(u)s.") % {"u": member.username})
    elif action == "unban":
        member.upload_banned, member.upload_ban_reason = False, ""
        member.save(update_fields=["upload_banned", "upload_ban_reason"])
        messages.success(request, _("Uploads re-enabled for @%(u)s.") % {"u": member.username})
    elif action == "suspend":
        member.is_suspended, member.suspension_reason = True, reason
        member.save(update_fields=["is_suspended", "suspension_reason"])
        messages.success(request, _("Account @%(u)s suspended.") % {"u": member.username})
    elif action == "unsuspend":
        member.is_suspended, member.suspension_reason = False, ""
        member.save(update_fields=["is_suspended", "suspension_reason"])
        messages.success(request, _("Account @%(u)s restored.") % {"u": member.username})
    elif action == "verify_email":
        member.mark_email_verified()
        messages.success(request, _("Email marked as verified."))
    elif action == "revoke_official":
        member.is_official = False
        member.save(update_fields=["is_official"])
        Listing.objects.filter(seller=member, exact_location=True).update(exact_location=False)
        messages.success(request, _("Official store status revoked."))
    return redirect("studio:user_detail", pk=pk)


# --------------------------------------------------------------------------
# Official store verification queue
# --------------------------------------------------------------------------
@staff_required
def verifications(request):
    status = request.GET.get("status", "pending")
    qs = StoreVerificationRequest.objects.select_related("user", "reviewed_by")
    if status in StoreVerificationRequest.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    counts = dict(StoreVerificationRequest.objects.values_list("status").annotate(n=Count("id")))
    return render(request, "studio/verifications.html", {
        "page": page, "status": status, "counts": counts, "statuses": StoreVerificationRequest.Status.choices,
    })


@staff_required
def verification_detail(request, pk):
    req = get_object_or_404(StoreVerificationRequest.objects.select_related("user", "reviewed_by"), pk=pk)
    other = StoreVerificationRequest.objects.filter(user=req.user).exclude(pk=pk)
    same_stir = StoreVerificationRequest.objects.filter(stir=req.stir).exclude(user=req.user)
    return render(request, "studio/verification_detail.html", {"req": req, "other": other, "same_stir": same_stir})


@staff_required
def verification_file(request, pk):
    req = get_object_or_404(StoreVerificationRequest, pk=pk)
    if not req.certificate:
        raise Http404
    content_type = mimetypes.guess_type(req.certificate.name)[0] or "application/octet-stream"
    response = FileResponse(req.certificate.open("rb"), content_type=content_type)
    response["Content-Disposition"] = f'inline; filename="certificate-{req.pk}{req.certificate.name[req.certificate.name.rfind("."):]}"'
    response["X-Frame-Options"] = "SAMEORIGIN"
    response["Cache-Control"] = "private, no-store"
    return response


@staff_required
@require_POST
def verification_action(request, pk):
    req = get_object_or_404(StoreVerificationRequest.objects.select_related("user"), pk=pk)
    action = request.POST.get("action")
    note = (request.POST.get("note") or "").strip()
    if action == "approve":
        with transaction.atomic():
            req.status = StoreVerificationRequest.Status.APPROVED
            req.admin_note = note
            req.reviewed_by, req.reviewed_at = request.user, timezone.now()
            req.save()
            store, _created = StoreProfile.objects.get_or_create(
                user=req.user,
                defaults={"store_name": req.store_name, "legal_name": req.legal_name, "stir": req.stir,
                          "address": req.address},
            )
            if not _created:
                store.store_name, store.legal_name, store.stir = req.store_name, req.legal_name, req.stir
                store.address = store.address or req.address
                store.verified_at = timezone.now()
                store.save()
            req.user.is_official = True
            req.user.save(update_fields=["is_official"])
        _notify(req.user, _("Your store is now an Official Store on Fonix"), "store_approved", {"req": req})
        messages.success(request, _("%(s)s is now an official store.") % {"s": req.store_name})
    elif action == "reject":
        if len(note) < 5:
            messages.error(request, _("Please explain why the request is rejected."))
            return redirect("studio:verification_detail", pk=pk)
        req.status = StoreVerificationRequest.Status.REJECTED
        req.admin_note = note
        req.reviewed_by, req.reviewed_at = request.user, timezone.now()
        req.save()
        _notify(req.user, _("Your official store application was not approved"), "store_rejected", {"req": req})
        messages.success(request, _("Request rejected."))
    return redirect("studio:verifications")


# --------------------------------------------------------------------------
# Phone catalog manager
# --------------------------------------------------------------------------
@staff_required
def catalog(request):
    brands = Brand.objects.annotate(n_models=Count("models", distinct=True), n_listings=Count("listings", distinct=True))
    form = BrandForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        brand = form.save()
        messages.success(request, _("Brand %(b)s added.") % {"b": brand.name})
        return redirect("studio:brand_detail", pk=brand.pk)
    test_q = request.GET.get("test", "").strip()
    test_result = None
    if test_q:
        res = resolve_query(test_q)
        test_result = {
            "normalized": res.normalized,
            "brands": Brand.objects.filter(pk__in=res.brand_ids),
            "models": PhoneModel.objects.filter(pk__in=res.model_ids).select_related("brand"),
            "leftover": res.leftover,
        }
    return render(request, "studio/catalog.html", {"brands": brands, "form": form, "test_q": test_q, "test_result": test_result})


@staff_required
def brand_detail(request, pk):
    brand = get_object_or_404(Brand, pk=pk)
    brand_form = BrandForm(instance=brand, prefix="b")
    model_form = PhoneModelForm(initial={"brand": brand}, prefix="m")
    if request.method == "POST":
        if request.POST.get("form") == "brand":
            brand_form = BrandForm(request.POST, request.FILES, instance=brand, prefix="b")
            if brand_form.is_valid():
                brand_form.save()
                messages.success(request, _("Brand saved."))
                return redirect("studio:brand_detail", pk=pk)
        elif request.POST.get("form") == "model":
            model_form = PhoneModelForm(request.POST, prefix="m")
            if model_form.is_valid():
                m = model_form.save()
                messages.success(request, _("Model %(m)s added.") % {"m": m.full_name})
                return redirect("studio:brand_detail", pk=pk)
    models_qs = brand.models.annotate(n_listings=Count("listings")).order_by("order", "-release_year", "name")
    return render(request, "studio/brand_detail.html", {
        "brand": brand, "brand_form": brand_form, "model_form": model_form, "models": models_qs,
    })


@staff_required
def model_edit(request, pk):
    obj = get_object_or_404(PhoneModel.objects.select_related("brand"), pk=pk)
    form = PhoneModelForm(request.POST or None, instance=obj)
    if request.method == "POST":
        if request.POST.get("action") == "delete":
            if obj.listings.exists():
                messages.error(request, _("This model is used by listings. Deactivate it instead."))
            else:
                brand_pk = obj.brand_id
                obj.delete()
                messages.success(request, _("Model deleted."))
                return redirect("studio:brand_detail", pk=brand_pk)
        elif form.is_valid():
            form.save()
            messages.success(request, _("Model saved."))
            return redirect("studio:brand_detail", pk=obj.brand_id)
    return render(request, "studio/model_edit.html", {"form": form, "obj": obj})
