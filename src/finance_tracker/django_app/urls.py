"""Invite-only identity and prototype routes; no public registration or Django admin."""

from django.contrib.auth.views import (
    LogoutView, PasswordResetCompleteView, PasswordResetDoneView,
)
from django.urls import path

from . import admin_views, mfa_views, views
from .identity.forms import ThrottledAuthenticationForm

urlpatterns = [
    path("login/", views.RoleLoginView.as_view(
        template_name="prototype/login.html",
        authentication_form=ThrottledAuthenticationForm,
    ), name="login"),
    path("login/anahtar/", mfa_views.verify, name="mfa_verify"),
    path("login/anahtar-kaydi/", mfa_views.enroll, name="mfa_enroll"),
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
    path("baslangic/", views.onboarding, name="onboarding"),
    path("accounts/", views.accounts, name="accounts"),
    path("accounts/create/", views.create_account, name="create_account"),
    path("accounts/<int:pk>/", views.account_detail, name="account_detail"),
    path("accounts/<int:pk>/geri-al/", views.undo_money_flow, name="undo_money_flow"),
    path("accounts/<int:pk>/ad/", views.rename_account, name="rename_account"),
    path("accounts/<int:pk>/arsiv/", views.archive_account, name="archive_account"),
    path("accounts/<int:pk>/akis/ekle/", views.create_recurring_flow, name="create_recurring_flow"),
    path("accounts/<int:pk>/akis/<int:flow_pk>/", views.edit_recurring_flow, name="edit_recurring_flow"),
    path("accounts/<int:pk>/akis/<int:flow_pk>/durdur/", views.stop_recurring_flow, name="stop_recurring_flow"),
    path("bildirimler/", views.notifications, name="notifications"),
    path("bildirimler/okundu/", views.mark_notifications_read, name="mark_notifications_read"),
    path("bildirimler/<int:pk>/okundu/", views.mark_notification_read, name="mark_notification_read"),
    path("fiyatlar/", views.prices, name="prices"),
    path("fiyatlar/guncelle/", views.refresh_prices, name="refresh_prices"),
    path("fiyatlar/<int:asset_pk>/", views.record_price, name="record_price"),
    path("gecmis/", views.history, name="history"),
    path("gecmis/onay/", views.confirm_interval, name="confirm_interval"),
    path("raporlar/", views.reports, name="reports"),
    path("raporlar/olustur/", views.create_report, name="create_report"),
    path("raporlar/zamanlama/", views.save_report_schedule, name="save_report_schedule"),
    path("raporlar/<int:pk>/", views.report_detail, name="report_detail"),
    path("hedefler/", views.goals, name="goals"),
    path("hedefler/ekle/", views.create_goal, name="create_goal"),
    path("hedefler/<int:pk>/", views.goal_detail, name="goal_detail"),
    path("hedefler/<int:pk>/hesaplar/", views.set_goal_accounts, name="set_goal_accounts"),
    path("hedefler/<int:pk>/kapat/", views.close_goal, name="close_goal"),
    path("profil/", views.profile, name="profile"),
    path("profil/disa-aktar/", views.export_data, name="export_data"),
    path("yonetim/", admin_views.members, name="admin_members"),
    path("yonetim/uyeler/<int:pk>/askiya-al/", admin_views.suspend, name="admin_suspend"),
    path("yonetim/uyeler/<int:pk>/etkinlestir/", admin_views.reactivate, name="admin_reactivate"),
    path("yonetim/davetler/", admin_views.invitations, name="admin_invitations"),
    path("yonetim/davetler/<int:pk>/iptal/", admin_views.revoke, name="admin_revoke"),
    path("yonetim/saglik/", admin_views.health, name="admin_health"),
    path("yonetim/anahtarlar/", mfa_views.keys, name="admin_keys"),
    path("yonetim/anahtarlar/dogrula/", mfa_views.step_up, name="admin_step_up"),
    path("yonetim/anahtarlar/<int:pk>/sil/", mfa_views.remove_key, name="admin_remove_key"),
]
