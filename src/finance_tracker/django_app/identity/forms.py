"""Presentation and email normalization around Django's authentication form."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm

from . import services


class PrototypeAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label="E-posta",
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "username"}),
    )
    password = forms.CharField(
        label="Şifre", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    remember = forms.BooleanField(label="Beni hatırla", label_suffix="", required=False)
    error_messages = {
        "invalid_login": "E-posta adresi veya şifre hatalı.",
        "inactive": "Bu kullanıcı hesabı etkin değil.",
    }

    def clean_username(self):
        return get_user_model().objects.normalize_email(self.cleaned_data["username"])


class ThrottledAuthenticationForm(PrototypeAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        # DEC-034: a superuser is never the Admin, and an Admin without a key must enroll first.
        # Same message as a wrong password, so roles stay hidden.
        if user.is_superuser or (user.is_staff and not user.admin_credentials.exists()):
            raise self.get_invalid_login_error()

    def clean(self):
        email = self.cleaned_data.get("username")
        if email and self.cleaned_data.get("password"):
            address = self.request.META.get("REMOTE_ADDR", "") if self.request else ""
            # Count before verifying; only real row locks stop parallel guesses slipping under the limit.
            if not (services.throttle_allows("login-ip", address)
                    and services.throttle_allows("login-email", email)):
                raise self.get_invalid_login_error()
        cleaned = super().clean()
        if self.user_cache:
            services.clear_throttle("login-email", email)
        return cleaned


class EnrollmentForm(forms.Form):
    email = forms.EmailField(label="E-posta", widget=forms.EmailInput(attrs={"autocomplete": "username"}))
    password = forms.CharField(
        label="Şifre", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    code = forms.CharField(label="Kayıt kodu", widget=forms.TextInput(attrs={"autocomplete": "off"}))

    def clean_email(self):
        return get_user_model().objects.normalize_email(self.cleaned_data["email"])


class VerifiedPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if user.email_verified)


class NewPasswordForm(SetPasswordForm):
    """Use the interface's "şifre" wording instead of Django's catalog labels."""

    error_messages = {**SetPasswordForm.error_messages, "password_mismatch": "İki şifre alanı eşleşmiyor."}

    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.fields["new_password1"].label = "Yeni şifre"
        self.fields["new_password2"].label = "Yeni şifre (tekrar)"
        self.fields["new_password2"].help_text = "Doğrulama için aynı şifreyi tekrar girin."


class InvitationForm(NewPasswordForm):
    email = forms.EmailField(label="E-posta", widget=forms.EmailInput(attrs={"autocomplete": "username"}))
    field_order = ["email", "new_password1", "new_password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(get_user_model()(), *args, **kwargs)

    def clean_email(self):
        # Set before password validation so similarity to the email is checked.
        self.user.email = get_user_model().objects.normalize_email(self.cleaned_data["email"])
        return self.user.email
