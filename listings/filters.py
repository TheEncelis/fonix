"""Marketplace search & filtering shared by the browse page and the AI assistant."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from django.db.models import Q, QuerySet

from catalog.models import Brand, District, PhoneModel, Region
from catalog.search import resolve_query

from .models import STORAGE_CHOICES, Listing

STORAGE_VALUES = {v for v, _l in STORAGE_CHOICES}
SORTS = {
    "new": ["-published_at"],
    "price_asc": ["price", "-published_at"],
    "price_desc": ["-price", "-published_at"],
    "popular": ["-views_count", "-published_at"],
}


def _int(value):
    try:
        return int(str(value).replace(" ", "").replace(" ", ""))
    except (TypeError, ValueError):
        return None


@dataclass
class SearchParams:
    q: str = ""
    brands: list = field(default_factory=list)
    model: PhoneModel | None = None
    condition: str = ""
    price_min: int | None = None
    price_max: int | None = None
    storage: list = field(default_factory=list)
    ram: list = field(default_factory=list)
    region: Region | None = None
    district: District | None = None
    official: bool = False
    has_box: bool = False
    imei: bool = False
    sort: str = "new"
    resolved_brand_ids: list = field(default_factory=list)
    resolved_model_ids: list = field(default_factory=list)

    @property
    def active_count(self) -> int:
        return sum([
            bool(self.brands), bool(self.model), bool(self.condition), bool(self.price_min),
            bool(self.price_max), bool(self.storage), bool(self.ram), bool(self.region),
            bool(self.district), self.official, self.has_box, self.imei,
        ])


def parse_params(get) -> SearchParams:
    p = SearchParams()
    p.q = (get.get("q") or "").strip()[:120]
    brand_slugs = [s for s in get.getlist("brand") if s]
    if brand_slugs:
        p.brands = list(Brand.objects.filter(slug__in=brand_slugs, is_active=True))
    model_id = _int(get.get("model"))
    if model_id:
        p.model = PhoneModel.objects.select_related("brand").filter(pk=model_id).first()
    if get.get("condition") in Listing.Condition.values:
        p.condition = get.get("condition")
    p.price_min = _int(get.get("price_min"))
    p.price_max = _int(get.get("price_max"))
    p.storage = [v for v in (_int(s) for s in get.getlist("storage")) if v in STORAGE_VALUES]
    p.ram = [v for v in (_int(s) for s in get.getlist("ram")) if v]
    if get.get("region"):
        p.region = Region.objects.filter(slug=get.get("region")).first()
    district_id = _int(get.get("district"))
    if district_id:
        p.district = District.objects.filter(pk=district_id).first()
    p.official = get.get("official") == "1"
    p.has_box = get.get("box") == "1"
    p.imei = get.get("imei") == "1"
    p.sort = get.get("sort") if get.get("sort") in SORTS else "new"
    return p


def apply_text_query(qs: QuerySet, q: str, params: SearchParams | None = None) -> QuerySet:
    resolved = resolve_query(q)
    if params is not None:
        params.resolved_brand_ids = resolved.brand_ids
        params.resolved_model_ids = resolved.model_ids
    if resolved.model_ids:
        qs = qs.filter(phone_model_id__in=resolved.model_ids)
    elif resolved.brand_ids:
        qs = qs.filter(brand_id__in=resolved.brand_ids)

    leftover = resolved.leftover
    storage_tokens = [int(t) for t in leftover if t.isdigit() and int(t) in STORAGE_VALUES and int(t) >= 32]
    if "1" in leftover and "tb" in leftover:
        storage_tokens.append(1024)
    if storage_tokens and resolved.matched:
        qs = qs.filter(storage_gb__in=storage_tokens)

    if not resolved.matched:
        words = [w for w in re.split(r"\s+", q) if len(w) >= 2][:5]
        for word in words:
            qs = qs.filter(
                Q(title__icontains=word) | Q(custom_model__icontains=word) | Q(description__icontains=word)
                | Q(brand__aliases__icontains=word) | Q(phone_model__aliases__icontains=word)
            )
    return qs


def filter_listings(qs: QuerySet, p: SearchParams) -> QuerySet:
    if p.q:
        qs = apply_text_query(qs, p.q, p)
    if p.model:
        qs = qs.filter(phone_model=p.model)
    elif p.brands:
        qs = qs.filter(brand__in=p.brands)
    if p.condition:
        qs = qs.filter(condition=p.condition)
    if p.price_min:
        qs = qs.filter(price__gte=p.price_min)
    if p.price_max:
        qs = qs.filter(price__lte=p.price_max)
    if p.storage:
        qs = qs.filter(storage_gb__in=p.storage)
    if p.ram:
        qs = qs.filter(ram_gb__in=p.ram)
    if p.district:
        qs = qs.filter(district=p.district)
    elif p.region:
        qs = qs.filter(region=p.region)
    if p.official:
        qs = qs.filter(seller__is_official=True)
    if p.has_box:
        qs = qs.filter(has_box=True)
    if p.imei:
        qs = qs.filter(imei_status=Listing.ImeiStatus.REGISTERED)
    return qs


def search_listings(get) -> tuple[QuerySet, SearchParams]:
    p = parse_params(get)
    qs = Listing.objects.public().select_related(
        "brand", "phone_model", "region", "district", "seller", "seller__store"
    ).prefetch_related("images")
    qs = filter_listings(qs, p).distinct()
    return qs.top_first(*SORTS[p.sort]), p
