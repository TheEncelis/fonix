"""Text normalisation helpers used for alias-aware, script-agnostic search.

Users in Uzbekistan type in Latin Uzbek, Cyrillic Uzbek/Russian and English,
often with phonetic spellings ("ayfon", "айфон", "iphone"). Everything is
lower-cased, transliterated from Cyrillic to Latin and stripped of punctuation
so that matching can happen on a single canonical form.
"""

import re
import unicodedata

CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
}

_APOSTROPHES = "'`ʻʼ‘’"
_NON_WORD = re.compile(r"[^a-z0-9+ ]+")
_SPACES = re.compile(r"\s+")


def transliterate(text: str) -> str:
    return "".join(CYR_TO_LAT.get(ch, ch) for ch in text)


def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    for ch in _APOSTROPHES:
        text = text.replace(ch, "")
    text = transliterate(text)
    text = text.replace("+", " plus ")
    # "15pro" -> "15 pro", "s24ultra" -> "s24 ultra"  (but keep "15t", "16e", "a05s", "9a")
    text = re.sub(r"(\d)([a-z]{2,})", r"\1 \2", text)
    text = _NON_WORD.sub(" ", text)
    tokens = [TOKEN_FOLD.get(t, t) for t in text.split()]
    return " ".join(t for t in tokens if t)


# Phonetic spellings of common model-name words -> canonical form
TOKEN_FOLD = {
    "maks": "max", "maxs": "max", "plyus": "plus", "plus": "plus", "pls": "plus",
    "layt": "lite", "lait": "lite", "nout": "note", "galaksi": "galaxy",
    "galaxi": "galaxy", "ultr": "ultra", "ultra": "ultra", "mini": "mini", "fould": "fold",
    "flips": "flip", "edj": "edge", "eydj": "edge", "proo": "pro",
    "gb": "", "gig": "", "gigabayt": "", "tb": "tb",
}


def split_aliases(raw: str) -> list[str]:
    return [a.strip() for a in re.split(r"[,\n;]", raw or "") if a.strip()]


def catalog_slug(name: str) -> str:
    """Slug that keeps '+' meaningful: 'Galaxy S25+' -> 'galaxy-s25-plus'."""
    from django.utils.text import slugify

    return slugify((name or "").replace("+", " plus "))
