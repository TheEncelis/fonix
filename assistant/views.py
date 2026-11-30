import json

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from listings.models import Listing

from .services import (AssistantError, build_system_prompt, call_deepseek, card, extract_intent, find_listings,
                       is_shopping_followup, normalize_uzbek_apostrophes, referenced_listings)

MAX_HISTORY = 10
MAX_MESSAGE_CHARS = 1500


@require_POST
def chat(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "login_required", "message": _("Please sign in to chat with Fonix AI.")}, status=401)
    try:
        body = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "bad_request"}, status=400)

    history = body.get("messages") or []
    clean = []
    for m in history[-MAX_HISTORY:]:
        role, content = m.get("role"), str(m.get("content") or "")[:MAX_MESSAGE_CHARS]
        if role in ("user", "assistant") and content.strip():
            clean.append({"role": role, "content": content})
    if not clean or clean[-1]["role"] != "user":
        return JsonResponse({"error": "bad_request"}, status=400)

    key = f"assistant-rate:{request.user.pk}"
    used = cache.get(key, 0)
    if used >= settings.ASSISTANT_RATE_LIMIT:
        return JsonResponse({"error": "rate_limited", "message": _("You've reached the hourly message limit. Please try again later.")}, status=429)
    cache.set(key, used + 1, 3600)

    page_listing = None
    listing_id = body.get("listing_id")
    if listing_id:
        candidate = Listing.objects.select_related("brand", "phone_model", "region", "district", "seller").filter(pk=listing_id).first()
        if candidate and (candidate.is_public or candidate.seller_id == request.user.pk or request.user.is_staff):
            page_listing = candidate

    # Extract filters from the latest message. Reuse the previous user turn only for
    # genuine shopping follow-ups ("cheaper ones?", "boshqa variant"), never for
    # general questions such as "IMEI nima?".
    user_turns = [m["content"] for m in clean if m["role"] == "user"]
    intent = extract_intent(user_turns[-1])
    if intent.is_empty and len(user_turns) > 1 and is_shopping_followup(user_turns[-1]):
        intent = extract_intent(" ".join(user_turns[-2:]))
    results = find_listings(intent)

    base_url = request.build_absolute_uri("/").rstrip("/")
    lang = (request.LANGUAGE_CODE or "uz")[:2]
    system = build_system_prompt(lang, request.user, page_listing, results, intent, base_url)
    try:
        answer = call_deepseek([{"role": "system", "content": system}, *clean])
    except AssistantError as exc:
        code = str(exc)
        msg = _("The assistant is not configured yet.") if code == "not_configured" else _("Fonix AI is temporarily unavailable. Please try again in a moment.")
        return JsonResponse({"error": code, "message": msg}, status=503)

    reply = answer["content"] or _("Sorry, I couldn't come up with an answer. Could you rephrase?")
    if lang == "uz":
        reply = normalize_uzbek_apostrophes(reply)
    # Show cards only for listings the answer actually recommends (links to).
    return JsonResponse({
        "reply": reply,
        "listings": [card(l) for l in referenced_listings(reply, results)][:4],
    })
