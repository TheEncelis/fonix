from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from catalog.models import Brand, Region
from catalog.search import suggest
from catalog.text import normalize_text
from core.images import process_image
from wallet.services import InsufficientFunds, PromotionNotAllowed, purchase_promotion

from .filters import search_listings
from .forms import ListingForm, PromotionForm
from .models import RAM_CHOICES, STORAGE_CHOICES, Favorite, Listing, ListingImage


# --------------------------------------------------------------------------
# Access control for posting
# --------------------------------------------------------------------------
def posting_allowed(view):
    """Gate listing creation/resubmission: verified email, no upload ban."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        user = request.user
        if user.upload_banned:
            return render(request, "listings/restricted.html", {"reason": user.upload_ban_reason}, status=403)
        if not user.email_verified:
            messages.warning(request, _("Please confirm your email address before posting a listing."))
            return redirect(f"{reverse('accounts:verify_notice')}?next={request.path}")
        return view(request, *args, **kwargs)

    return wrapper


# --------------------------------------------------------------------------
# Browse & search
# --------------------------------------------------------------------------
def listing_list(request):
    qs, params = search_listings(request.GET)
    page = Paginator(qs, 24).get_page(request.GET.get("page"))
    resolved_label = ""
    if params.q and params.resolved_model_ids:
        from catalog.models import PhoneModel

        names = [m.full_name for m in PhoneModel.objects.filter(pk__in=params.resolved_model_ids).select_related("brand")[:3]]
        resolved_label = ", ".join(names)
    elif params.q and params.resolved_brand_ids:
        resolved_label = ", ".join(Brand.objects.filter(pk__in=params.resolved_brand_ids).values_list("name", flat=True))
    favorite_ids = set()
    if request.user.is_authenticated:
        favorite_ids = set(Favorite.objects.filter(user=request.user).values_list("listing_id", flat=True))
    ctx = {
        "page": page,
        "params": params,
        "resolved_label": resolved_label,
        "brands": Brand.objects.filter(is_active=True),
        "regions": Region.objects.prefetch_related("districts"),
        "ram_choices": RAM_CHOICES,
        "storage_choices": [c for c in STORAGE_CHOICES if c[0] >= 32],
        "favorite_ids": favorite_ids,
        "selected_brand_slugs": [b.slug for b in params.brands],
        "catalog_json": _catalog_json(),
    }
    template = "listings/_results.html" if request.headers.get("X-Partial") == "1" else "listings/list.html"
    return render(request, template, ctx)


def _catalog_json():
    from catalog.models import PhoneModel

    brands = [
        {"id": b.id, "slug": b.slug, "name": b.name, "terms": " ".join(sorted(b.search_terms()))}
        for b in Brand.objects.filter(is_active=True)
    ]
    models = [
        {"id": m.id, "brand": m.brand_id, "name": m.name, "mem": m.memory_list, "year": m.release_year,
         "terms": " ".join(sorted(normalize_text(a) for a in [m.name, *m.alias_list]))}
        for m in PhoneModel.objects.filter(is_active=True, brand__is_active=True).select_related("brand")
    ]
    return {"brands": brands, "models": models}


def _regions_json():
    return [
        {"id": r.id, "slug": r.slug, "name": r.name, "lat": float(r.latitude), "lng": float(r.longitude),
         "districts": [{"id": d.id, "name": d.name, "lat": float(d.latitude), "lng": float(d.longitude)}
                       for d in r.districts.all()]}
        for r in Region.objects.prefetch_related("districts")
    ]


def listing_detail(request, pk, slug=None):
    listing = get_object_or_404(
        Listing.objects.select_related("brand", "phone_model", "region", "district", "seller", "seller__store")
        .prefetch_related("images"),
        pk=pk,
    )
    is_owner = request.user.is_authenticated and request.user.pk == listing.seller_id
    is_staff = request.user.is_authenticated and request.user.is_staff
    if not listing.is_public and not (is_owner or is_staff):
        raise Http404
    if slug != listing.slug:
        return redirect(listing.get_absolute_url(), permanent=True)

    if listing.is_public and not is_owner:
        seen = request.session.get("seen_listings", [])
        if listing.pk not in seen:
            Listing.objects.filter(pk=listing.pk).update(views_count=F("views_count") + 1)
            seen = (seen + [listing.pk])[-200:]
            request.session["seen_listings"] = seen

    similar = (
        Listing.objects.public().exclude(pk=listing.pk).filter(brand=listing.brand)
        .select_related("brand", "phone_model", "region", "district", "seller").prefetch_related("images")
        .order_by("-published_at")[:4]
    )
    is_favorite = request.user.is_authenticated and Favorite.objects.filter(user=request.user, listing=listing).exists()
    seller_count = Listing.objects.public().filter(seller=listing.seller).count()
    return render(request, "listings/detail.html", {
        "listing": listing, "similar": similar, "is_owner": is_owner, "is_favorite": is_favorite,
        "seller_count": seller_count, "images": list(listing.images.all()),
    })


@require_GET
def contact(request, pk):
    """Reveal seller contacts ("Bog'lanish") — available to guests too."""
    listing = get_object_or_404(Listing.objects.select_related("seller"), pk=pk)
    if not listing.is_public and not (request.user.is_authenticated and (request.user.is_staff or request.user.pk == listing.seller_id)):
        raise Http404
    revealed = request.session.get("revealed", [])
    if listing.pk not in revealed:
        Listing.objects.filter(pk=listing.pk).update(contact_views=F("contact_views") + 1)
        request.session["revealed"] = (revealed + [listing.pk])[-200:]
    seller = listing.seller
    return JsonResponse({
        "phone": seller.phone,
        "phone_display": seller.phone_display,
        "telegram": listing.telegram or seller.telegram,
        "telegram_url": listing.telegram_url,
        "name": seller.display_name,
    })


# --------------------------------------------------------------------------
# Create / edit / lifecycle
# --------------------------------------------------------------------------
def _save_photos(listing, form):
    removed = form.removed_image_ids()
    if removed:
        for img in listing.images.filter(pk__in=removed):
            img.delete()
    start = (listing.images.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    for i, upload in enumerate(form.cleaned_data.get("photos") or []):
        processed = process_image(upload)
        ListingImage.objects.create(
            listing=listing, image=processed.image, thumbnail=processed.thumbnail,
            width=processed.width, height=processed.height, order=start + i,
        )
    cover = form.cleaned_data.get("cover_image")
    if cover and cover.isdigit() and listing.images.filter(pk=int(cover)).exists():
        for idx, img in enumerate(sorted(listing.images.all(), key=lambda im: (im.pk != int(cover), im.order, im.pk))):
            if img.order != idx:
                ListingImage.objects.filter(pk=img.pk).update(order=idx)


def _form_context(form, listing=None, user=None):
    existing = list(listing.images.all()) if listing else []
    return {
        "form": form, "listing": listing, "existing_images": existing,
        "catalog_json": _catalog_json(), "regions_json": _regions_json(),
        "is_official": bool(user and user.is_official),
        "store_location": (
            {"lat": float(user.store.latitude), "lng": float(user.store.longitude)}
            if user and user.is_official and hasattr(user, "store") and user.store.has_location else None
        ),
        "max_photos": settings.LISTING_MAX_PHOTOS,
    }


@posting_allowed
def listing_create(request):
    form = ListingForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                listing = form.save(commit=False)
                listing.seller = request.user
                listing.status = Listing.Status.PENDING
                form.apply_location(listing)
                listing.save()
                _save_photos(listing, form)
        except ValidationError as exc:  # undecodable image
            form.add_error("photos", exc)
            return render(request, "listings/form.html", _form_context(form, user=request.user))
        messages.success(request, _("Your listing was submitted for review. We usually moderate within a few hours."))
        return redirect("accounts:dashboard")
    return render(request, "listings/form.html", _form_context(form, user=request.user))


@posting_allowed
def listing_edit(request, pk):
    listing = get_object_or_404(Listing, pk=pk, seller=request.user)
    if listing.status == Listing.Status.SOLD:
        messages.info(request, _("Sold listings cannot be edited."))
        return redirect("accounts:dashboard")
    form = ListingForm(request.POST or None, request.FILES or None, instance=listing, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                listing = form.save(commit=False)
                form.apply_location(listing)
                listing.status = Listing.Status.PENDING
                listing.rejection_reason = ""
                listing.submitted_at = timezone.now()
                listing.save()
                _save_photos(listing, form)
        except ValidationError as exc:
            form.add_error("photos", exc)
            return render(request, "listings/form.html", _form_context(form, listing, request.user))
        messages.success(request, _("Changes saved. The listing was sent for review again."))
        return redirect("accounts:dashboard")
    return render(request, "listings/form.html", _form_context(form, listing, request.user))


@login_required
@require_POST
def listing_mark_sold(request, pk):
    listing = get_object_or_404(Listing, pk=pk, seller=request.user)
    listing.status = Listing.Status.SOLD
    listing.top_until = None
    listing.is_top_manual = False
    listing.save()
    messages.success(request, _("The listing has been marked as sold."))
    return redirect("accounts:dashboard")


@login_required
@require_POST
def listing_delete(request, pk):
    listing = get_object_or_404(Listing, pk=pk, seller=request.user)
    for img in listing.images.all():
        img.delete()
    listing.delete()
    messages.success(request, _("Listing deleted."))
    return redirect("accounts:dashboard")


@login_required
@require_POST
def favorite_toggle(request, pk):
    listing = get_object_or_404(Listing, pk=pk)
    fav, created = Favorite.objects.get_or_create(user=request.user, listing=listing)
    if not created:
        fav.delete()
    if request.headers.get("Accept", "").startswith("application/json"):
        return JsonResponse({"favorite": created, "count": Favorite.objects.filter(user=request.user).count()})
    return redirect(request.POST.get("next") or listing.get_absolute_url())


@login_required
def favorites(request):
    favs = (Favorite.objects.filter(user=request.user)
            .select_related("listing", "listing__brand", "listing__phone_model", "listing__region",
                            "listing__district", "listing__seller")
            .prefetch_related("listing__images"))
    listings = [f.listing for f in favs]
    return render(request, "listings/favorites.html", {"listings": listings, "favorite_ids": {l.pk for l in listings}})


# --------------------------------------------------------------------------
# Promotion ("Top")
# --------------------------------------------------------------------------
@login_required
def listing_promote(request, pk):
    listing = get_object_or_404(Listing.objects.prefetch_related("images"), pk=pk, seller=request.user)
    form = PromotionForm(request.POST or None, initial={"days": 7})
    if request.method == "POST" and form.is_valid():
        try:
            promo = purchase_promotion(request.user, listing, form.cleaned_data["days"])
        except InsufficientFunds:
            messages.error(request, _("Not enough funds in your wallet. Please top up your balance."))
            return redirect("wallet:index")
        except PromotionNotAllowed as exc:
            messages.error(request, str(exc))
            return redirect("accounts:dashboard")
        messages.success(request, _("Your listing is now in TOP until %(date)s.") % {
            "date": timezone.localtime(promo.ends_at).strftime("%d.%m.%Y %H:%M")})
        return redirect("accounts:dashboard")
    return render(request, "listings/promote.html", {
        "listing": listing, "form": form, "tiers": settings.PROMOTION_TIERS,
    })


@login_required
@require_POST
def listing_bump(request, pk):
    """Move a listing with active TOP to the first TOP position (once per cooldown period)."""
    listing = get_object_or_404(Listing, pk=pk, seller=request.user)
    if listing.status != Listing.Status.APPROVED or not listing.is_promoted:
        messages.error(request, _("Only listings with an active TOP can be bumped."))
    elif not listing.can_bump:
        messages.warning(request, _("You can bump this listing again at %(time)s.") % {
            "time": timezone.localtime(listing.next_bump_at).strftime("%d.%m %H:%M")})
    else:
        listing.bump()
        messages.success(request, _("The listing was moved to the first position in TOP."))
    nxt = request.POST.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect("accounts:dashboard")


# --------------------------------------------------------------------------
# Small JSON APIs
# --------------------------------------------------------------------------
@require_GET
def api_suggest(request):
    return JsonResponse({"results": suggest(request.GET.get("q", ""))})
