from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import render
from django.template.loader import select_template
from django.utils.translation import get_language

from catalog.models import Brand
from listings.models import Favorite, Listing

User = get_user_model()


def _card_qs():
    return Listing.objects.public().select_related(
        "brand", "phone_model", "region", "district", "seller", "seller__store"
    ).prefetch_related("images")


def home(request):
    top = list(_card_qs().promoted().top_first("-published_at")[:8])
    latest = _card_qs().exclude(pk__in=[l.pk for l in top]).order_by("-published_at")[:12]
    # Brands with the most live listings first; "popular" brands fill the row when the catalog is sparse
    brands = (Brand.objects.filter(is_active=True)
              .annotate(n=Count("listings", filter=Q(listings__status=Listing.Status.APPROVED)))
              .order_by("-n", "-is_popular", "order")[:8])
    stores = (User.objects.filter(is_official=True, is_suspended=False).select_related("store")
              .annotate(n=Count("listings", filter=Q(listings__status=Listing.Status.APPROVED)))
              .order_by("-n")[:6])
    stats = {
        "listings": Listing.objects.public().count(),
        "stores": User.objects.filter(is_official=True).count(),
        "brands": Brand.objects.filter(is_active=True).count(),
    }
    favorite_ids = set()
    if request.user.is_authenticated:
        favorite_ids = set(Favorite.objects.filter(user=request.user).values_list("listing_id", flat=True))
    return render(request, "core/home.html", {
        "top": top, "latest": latest, "brands": brands, "stores": stores, "stats": stats,
        "favorite_ids": favorite_ids,
    })


STATIC_PAGES = {"privacy", "terms", "safety"}


def static_page(request, page):
    if page not in STATIC_PAGES:
        raise Http404
    lang = (get_language() or "uz")[:2]
    template = select_template([f"pages/{page}_{lang}.html", f"pages/{page}_uz.html"])
    return render(request, "pages/page.html", {"page": page, "content_template": template.template.name})


def credits(request):
    """Authors and licences of demo photos and brand logos (required by CC BY / CC BY-SA)."""
    import json
    from pathlib import Path

    from django.conf import settings

    data_dir = Path(settings.BASE_DIR) / "data"
    photos, logos = {}, {}
    manifest = data_dir / "demo_photos" / "manifest.json"
    if manifest.exists():
        photos = {k: v for k, v in json.loads(manifest.read_text(encoding="utf-8")).items() if v}
    logo_credits = data_dir / "brand_logos" / "CREDITS.json"
    if logo_credits.exists():
        logos = json.loads(logo_credits.read_text(encoding="utf-8"))
    return render(request, "pages/credits.html", {"photos": photos, "logos": logos})


def stores(request):
    qs = (User.objects.filter(is_official=True, is_suspended=False).select_related("store", "store__region")
          .annotate(n=Count("listings", filter=Q(listings__status=Listing.Status.APPROVED))).order_by("-n"))
    return render(request, "core/stores.html", {"stores": qs})


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
