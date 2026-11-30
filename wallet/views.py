from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import render


@login_required
def wallet_index(request):
    txns = request.user.transactions.select_related("created_by")
    page = Paginator(txns, 20).get_page(request.GET.get("page"))
    promotions = request.user.promotions.select_related("listing")[:5]
    return render(request, "wallet/index.html", {
        "page": page,
        "tiers": settings.PROMOTION_TIERS,
        "promotions": promotions,
        "telegram": settings.TOPUP_TELEGRAM,
    })
