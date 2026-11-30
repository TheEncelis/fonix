from django.urls import path

from . import views

app_name = "studio"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("listings/", views.listings, name="listings"),
    path("listings/bulk/", views.listings_bulk, name="listings_bulk"),
    path("listings/<int:pk>/", views.listing_review, name="listing_review"),
    path("listings/<int:pk>/action/", views.listing_action, name="listing_action"),
    path("users/", views.users, name="users"),
    path("users/<int:pk>/", views.user_detail, name="user_detail"),
    path("users/<int:pk>/action/", views.user_action, name="user_action"),
    path("verifications/", views.verifications, name="verifications"),
    path("verifications/<int:pk>/", views.verification_detail, name="verification_detail"),
    path("verifications/<int:pk>/file/", views.verification_file, name="verification_file"),
    path("verifications/<int:pk>/action/", views.verification_action, name="verification_action"),
    path("catalog/", views.catalog, name="catalog"),
    path("catalog/brands/<int:pk>/", views.brand_detail, name="brand_detail"),
    path("catalog/models/<int:pk>/", views.model_edit, name="model_edit"),
]
