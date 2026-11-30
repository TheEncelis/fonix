from django.urls import path

from . import views

app_name = "listings"

urlpatterns = [
    path("phones/", views.listing_list, name="list"),
    path("phones/<int:pk>/", views.listing_detail, name="detail_short"),
    path("phones/<int:pk>/contact/", views.contact, name="contact"),
    path("phones/<int:pk>/favorite/", views.favorite_toggle, name="favorite"),
    path("phones/<int:pk>/<slug:slug>/", views.listing_detail, name="detail"),
    path("sell/", views.listing_create, name="create"),
    path("account/listings/<int:pk>/edit/", views.listing_edit, name="edit"),
    path("account/listings/<int:pk>/sold/", views.listing_mark_sold, name="mark_sold"),
    path("account/listings/<int:pk>/delete/", views.listing_delete, name="delete"),
    path("account/listings/<int:pk>/promote/", views.listing_promote, name="promote"),
    path("account/listings/<int:pk>/bump/", views.listing_bump, name="bump"),
    path("account/saved/", views.favorites, name="favorites"),
    path("api/suggest/", views.api_suggest, name="suggest"),
]
