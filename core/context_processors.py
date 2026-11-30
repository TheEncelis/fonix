import os

from django.conf import settings


def _asset_version():
    """Cache-busting token derived from the built CSS/JS modification times."""
    stamps = []
    for rel in ("css/app.css", "js/app.js"):
        try:
            stamps.append(int(os.path.getmtime(settings.BASE_DIR / "static" / rel)))
        except OSError:
            pass
    return str(max(stamps)) if stamps else "1"


def site(request):
    user = getattr(request, "user", None)
    ctx = {
        "SITE_NAME": "Fonix",
        "SITE_URL": settings.SITE_URL,
        "TOPUP_TELEGRAM": settings.TOPUP_TELEGRAM,
        "ASSISTANT_ENABLED": bool(settings.DEEPSEEK_API_KEY),
        "ASSET_VERSION": _asset_version(),
    }
    if user is not None and user.is_authenticated:
        from listings.models import Favorite

        ctx["favorite_count"] = Favorite.objects.filter(user=user).count()
        path = request.path
        if user.is_staff and "/studio/" in path:
            from accounts.models import StoreVerificationRequest
            from listings.models import Listing

            ctx["studio_pending"] = Listing.objects.filter(status=Listing.Status.PENDING).count()
            ctx["studio_verif"] = StoreVerificationRequest.objects.filter(status="pending").count()
    return ctx
