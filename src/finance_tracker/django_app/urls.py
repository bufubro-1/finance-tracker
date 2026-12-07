"""Invite-only identity and local prototype routes; no public registration or admin."""

from django.contrib.auth.views import (
    LoginView, LogoutView, PasswordResetCompleteView, PasswordResetDoneView,
)
from django.urls import path

from . import views
from .identity.forms import ThrottledAuthenticationForm

urlpatterns = [
    path("login/", LoginView.as_view(
        template_name="prototype/login.html",
        authentication_form=ThrottledAuthenticationForm,
    ), name="login"),
    path("logout/", LogoutView.as_view(redirect_field_name=None), name="logout"),
    path("invite/<str:token>/", views.accept_invitation, name="accept_invitation"),
    path("password_reset/", views.ThrottledPasswordResetView.as_view(), name="password_reset"),
    path("password_reset/done/", PasswordResetDoneView.as_view(
        template_name="prototype/auth_message.html", extra_context={
            "heading": "E-postanızı kontrol edin",
            "message": "Bu adres kayıtlı ve doğrulanmışsa şifre sıfırlama bağlantısı gönderilecek.",
        },
    ), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", views.VerifiedPasswordResetConfirmView.as_view(),
         name="password_reset_confirm"),
    path("reset/done/", PasswordResetCompleteView.as_view(
        template_name="prototype/auth_message.html", extra_context={
            "heading": "Şifreniz değiştirildi", "message": "Yeni şifrenizle giriş yapabilirsiniz.",
        },
    ), name="password_reset_complete"),
    path("", views.dashboard, name="dashboard"),
    path("accounts/", views.accounts, name="accounts"),
    path("accounts/create/", views.create_account, name="create_account"),
]
