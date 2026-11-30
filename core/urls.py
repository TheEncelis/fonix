from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("stores/", views.stores, name="stores"),
    path("page/credits/", views.credits, name="credits"),
    path("page/<slug:page>/", views.static_page, name="page"),
]
