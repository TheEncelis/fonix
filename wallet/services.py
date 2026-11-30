"""Wallet operations. All balance changes go through these functions so that the
balance and the transaction ledger always stay consistent (row-locked, atomic)."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Promotion, WalletTransaction


class InsufficientFunds(Exception):
    pass


class PromotionNotAllowed(Exception):
    pass


def get_tier(days: int) -> dict | None:
    return next((t for t in settings.PROMOTION_TIERS if t["days"] == days), None)


@transaction.atomic
def adjust_balance(user, amount: int, kind: str, description: str = "", created_by=None) -> WalletTransaction:
    User = get_user_model()
    locked = User.objects.select_for_update().get(pk=user.pk)
    new_balance = locked.balance + amount
    if new_balance < 0:
        raise InsufficientFunds()
    locked.balance = new_balance
    locked.save(update_fields=["balance"])
    user.balance = new_balance
    return WalletTransaction.objects.create(
        user=locked, kind=kind, amount=amount, balance_after=new_balance,
        description=description[:255], created_by=created_by,
    )


@transaction.atomic
def purchase_promotion(user, listing, days: int) -> Promotion:
    from listings.models import Listing

    tier = get_tier(days)
    if not tier:
        raise PromotionNotAllowed(_("Unknown promotion plan."))
    listing = Listing.objects.select_for_update().get(pk=listing.pk)
    if listing.seller_id != user.pk:
        raise PromotionNotAllowed(_("You can only promote your own listings."))
    if listing.status != Listing.Status.APPROVED:
        raise PromotionNotAllowed(_("Only approved listings can be promoted."))

    txn = adjust_balance(
        user, -tier["price"], WalletTransaction.Kind.PROMOTION,
        description=f"TOP {days}d — #{listing.pk} {listing.title}",
    )
    now = timezone.now()
    start = listing.top_until if listing.top_until and listing.top_until > now else now
    end = start + timedelta(days=days)
    was_promoted = listing.is_promoted
    listing.top_until = end
    if not was_promoted:
        listing.bumped_at = now  # a newly started TOP goes to the first position
    listing.save(update_fields=["top_until", "bumped_at", "updated_at"])
    return Promotion.objects.create(
        listing=listing, user=user, days=days, price=tier["price"],
        starts_at=start, ends_at=end, transaction=txn,
    )
