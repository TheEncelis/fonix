"""Root URL configuration.

The public site and the Admin Studio are wrapped in ``i18n_patterns`` so every
page is available in Uzbek (default, no prefix), Russian (/ru/) and English (/en/).
The default Django admin is intentionally NOT mounted — operations live in /studio/.
"""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path, re_path
from django.views.static import serve
from django.views.i18n import set_language

urlpatterns = [
    path("i18n/setlang/", set_language, name="set_language"),
]

urlpatterns += i18n_patterns(
    path("", include("core.urls")),
    path("", include("accounts.urls")),
    path("", include("listings.urls")),
    path("", include("wallet.urls")),
    path("studio/", include("studio.urls")),
    path("assistant/", include("assistant.urls")),
    prefix_default_language=False,
)

if settings.SERVE_MEDIA:
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]

handler404 = "core.views.error_404"
handler500 = "core.views.error_500"
