"""Alias-aware resolution of free-text queries onto the standardized catalog.

``resolve_query("ayfon 15 pro max 256")`` -> brand Apple, model iPhone 15 Pro Max,
leftover tokens ["256"]. The index is small (hundreds of rows) and cached in
process memory; it is invalidated whenever a Brand or PhoneModel is saved.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Brand, PhoneModel
from .text import normalize_text

INDEX_CACHE_KEY = "catalog:search-index:v1"

# Generic words that must never be fuzzy-matched to a brand ("phone" ~ "iphone")
FUZZY_STOPWORDS = {
    "phone", "phones", "telefon", "telefonlar", "smartphone", "smartfon", "smartfonlar", "mobile", "mobil",
    "price", "narx", "narxi", "camera", "kamera", "battery", "batareya", "best", "good", "yaxshi", "zor",
}


@dataclass
class ResolvedQuery:
    raw: str
    normalized: str
    brand_ids: list[int] = field(default_factory=list)
    model_ids: list[int] = field(default_factory=list)
    leftover: list[str] = field(default_factory=list)

    @property
    def matched(self) -> bool:
        return bool(self.brand_ids or self.model_ids)


def _build_index():
    brands, models = [], []
    for b in Brand.objects.filter(is_active=True):
        brands.append({"id": b.id, "name": b.name, "terms": sorted(b.search_terms(), key=len, reverse=True)})
    brand_terms = {b["id"]: b["terms"] for b in brands}
    for m in PhoneModel.objects.filter(is_active=True, brand__is_active=True).select_related("brand"):
        terms = set(m.search_terms())
        # Allow "<brand alias> <model>" combos: "ayfon 15 pro" -> "iphone 15 pro"
        model_norm = normalize_text(m.name)
        for bt in brand_terms.get(m.brand_id, []):
            terms.add(f"{bt} {model_norm}")
            # Apple models already contain the word iPhone; allow "ayfon 15 pro"
            stripped = re.sub(r"^(iphone|galaxy|redmi|poco|pixel|honor|mi)\s+", "", model_norm)
            if stripped != model_norm:
                terms.add(f"{bt} {stripped}")
        models.append(
            {"id": m.id, "brand_id": m.brand_id, "name": m.full_name,
             "terms": sorted(terms, key=len, reverse=True)}
        )
    return {"brands": brands, "models": models}


def get_index():
    index = cache.get(INDEX_CACHE_KEY)
    if index is None:
        index = _build_index()
        cache.set(INDEX_CACHE_KEY, index, 60 * 30)
    return index


@receiver([post_save, post_delete], sender=Brand)
@receiver([post_save, post_delete], sender=PhoneModel)
def _invalidate_index(**kwargs):
    cache.delete(INDEX_CACHE_KEY)


def _contains_phrase(haystack: str, phrase: str) -> bool:
    return bool(phrase) and re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", haystack) is not None


def resolve_query(raw: str) -> ResolvedQuery:
    norm = normalize_text(raw)
    result = ResolvedQuery(raw=raw or "", normalized=norm)
    if not norm:
        return result
    index = get_index()
    consumed = norm

    # 1. Longest model phrase wins ("iphone 15 pro max" before "iphone 15")
    best_len = 0
    model_hits: list[tuple[int, dict, str]] = []
    for m in index["models"]:
        for term in m["terms"]:
            if len(term) >= 2 and _contains_phrase(norm, term):
                model_hits.append((len(term), m, term))
                break
    if model_hits:
        best_len = max(h[0] for h in model_hits)
        for length, m, term in model_hits:
            if length == best_len:
                result.model_ids.append(m["id"])
                if m["brand_id"] not in result.brand_ids:
                    result.brand_ids.append(m["brand_id"])
                consumed = consumed.replace(term, " ")

    # 2. Brand aliases (exact phrase, then fuzzy token match for typos)
    if not result.brand_ids:
        for b in index["brands"]:
            for term in b["terms"]:
                if _contains_phrase(norm, term):
                    result.brand_ids.append(b["id"])
                    consumed = consumed.replace(term, " ")
                    break
    if not result.brand_ids:
        vocab = {t: b["id"] for b in index["brands"] for t in b["terms"] if len(t) >= 4}
        for token in norm.split():
            if len(token) < 4 or token in FUZZY_STOPWORDS:
                continue
            close = difflib.get_close_matches(token, vocab.keys(), n=1, cutoff=0.82)
            if close:
                result.brand_ids.append(vocab[close[0]])
                consumed = consumed.replace(token, " ")
                break

    result.leftover = [t for t in consumed.split() if t]
    return result


def suggest(raw: str, limit: int = 8) -> list[dict]:
    """Autocomplete suggestions for the search bar."""
    norm = normalize_text(raw)
    if len(norm) < 2:
        return []
    index = get_index()
    out: list[tuple[int, dict]] = []
    for m in index["models"]:
        for term in m["terms"]:
            if term.startswith(norm) or f" {norm}" in f" {term}":
                score = 0 if term.startswith(norm) else 1
                out.append((score, {"type": "model", "id": m["id"], "label": m["name"]}))
                break
    for b in index["brands"]:
        if any(t.startswith(norm) for t in b["terms"]):
            out.insert(0, (-1, {"type": "brand", "id": b["id"], "label": b["name"]}))
    if not out:
        res = resolve_query(raw)
        for bid in res.brand_ids:
            name = next((b["name"] for b in index["brands"] if b["id"] == bid), None)
            if name:
                out.append((0, {"type": "brand", "id": bid, "label": name}))
    out.sort(key=lambda x: x[0])
    seen, final = set(), []
    for _, item in out:
        key = (item["type"], item["id"])
        if key not in seen:
            seen.add(key)
            final.append(item)
    return final[:limit]
