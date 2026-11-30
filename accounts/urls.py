from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("username-check/", views.username_check, name="username_check"),
    path("verify/", views.verify_notice, name="verify_notice"),
    path("verify/resend/", views.resend_verification, name="resend_verification"),
    path("verify/<str:token>/", views.verify_email, name="verify_email"),
    path("account/", views.dashboard, name="dashboard"),
    path("account/settings/", views.account_settings, name="settings"),
    path("account/official/", views.apply_official, name="apply_official"),
    path("account/store/", views.store_profile_edit, name="store_profile"),
    path("password/reset/", views.password_reset, name="password_reset"),
    path("password/reset/sent/", views.password_reset_done, name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", views.password_reset_confirm, name="password_reset_confirm"),
    path("password/reset/complete/", views.password_reset_complete, name="password_reset_complete"),
    path("u/<str:username>/", views.seller_profile, name="seller"),
]
