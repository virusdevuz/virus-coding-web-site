from __future__ import annotations

import json

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .models import AnalyticsEvent
from .services import track_event


@require_POST
def pwa_event(request):
    kind = (request.POST.get("event") or "").strip()
    if not kind and request.content_type == "application/json":
        try:
            kind = str(json.loads(request.body or b"{}").get("event", "")).strip()
        except (TypeError, ValueError):
            kind = ""
    allowed = {
        "prompt": AnalyticsEvent.Kind.PWA_PROMPT,
        "installed": AnalyticsEvent.Kind.PWA_INSTALLED,
        "dismissed": AnalyticsEvent.Kind.PWA_DISMISSED,
    }
    if kind not in allowed:
        return JsonResponse({"ok": False}, status=400)
    track_event(request, allowed[kind], metadata={"source": "install_button"})
    return JsonResponse({"ok": True})
