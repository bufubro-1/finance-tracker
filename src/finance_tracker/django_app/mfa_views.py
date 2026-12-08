"""DEC-034: the key step between an Admin's password and session, enrollment and key upkeep."""

from django.contrib.auth import get_user_model, login, logout
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from .admin_views import admin_only
from .identity import services as identity
from .identity import webauthn_adapter
from .identity.forms import EnrollmentForm
from .services import utc_now

# Lifetime of a pending login and a challenge, and how recent a key use must be to change keys.
CEREMONY_SECONDS = 300
KEY_FAILED = "Anahtar doğrulanamadı. Tekrar deneyin."
ENROLL_FAILED = "Anahtar kaydı yapılamadı. Bilgilerinizi kontrol edin veya yeni bir kayıt kodu isteyin."


def _now():
    return utc_now().timestamp()


def _live(state):
    return state is not None and state["expires"] > _now()


def _offer(request, name, offered):
    """Keep one single-use challenge per ceremony; return the browser options."""
    options, challenge = offered
    request.session[name] = {"value": challenge, "expires": _now() + CEREMONY_SECONDS}
    return options


def _use_key(request, user, name):
    """Consume the named challenge, pass or fail, and return the key that signed it or None."""
    state = request.session.pop(name, None)
    address = request.META.get("REMOTE_ADDR", "")
    # Every attempt counts, including one without a live challenge.
    if not (identity.throttle_allows("mfa-ip", address)
            and identity.throttle_allows("mfa-user", user.pk) and _live(state)):
        return None
    try:
        key = identity.verify_assertion(user, request.POST.get("credential", ""), state["value"])
    except identity.MfaError:
        return None
    identity.clear_throttle("mfa-user", user.pk)
    return key


def _remember(request, key):
    request.session["mfa_credential"] = key.pk
    request.session["mfa_at"] = _now()


def start_pending(request, user):
    """The password was right: remember only who must now present a key. Nobody is signed in."""
    logout(request)
    request.session.cycle_key()
    request.session["mfa_pending"] = {
        "user": user.pk, "hash": user.get_session_auth_hash(), "expires": _now() + CEREMONY_SECONDS,
    }


def _admin(pk):
    return get_user_model().objects.filter(pk=pk, is_active=True, is_staff=True, is_superuser=False).first()


def _pending_user(request):
    state = request.session.get("mfa_pending")
    user = _admin(state["user"]) if _live(state) else None
    # A password change while pending invalidates the pending login.
    if user is None or not constant_time_compare(state["hash"], user.get_session_auth_hash()):
        return None
    return user


@never_cache
@require_http_methods(["GET", "POST"])
def verify(request):
    user = _pending_user(request)
    if user is None:
        request.session.pop("mfa_pending", None)
        return redirect("login")
    error = None
    if request.method == "POST":
        key = _use_key(request, user, "mfa_challenge")
        if key is not None:
            del request.session["mfa_pending"]
            login(request, user)
            _remember(request, key)
            return redirect("admin_members")
        error = KEY_FAILED
    options = _offer(request, "mfa_challenge",
                     webauthn_adapter.authentication_options(identity.credential_ids(user)))
    return render(request, "prototype/webauthn.html", {
        "heading": "Güvenlik anahtarı", "intro": "Girişi güvenlik anahtarınız veya geçiş anahtarınızla tamamlayın.",
        "error": error, "options": options, "mode": "get", "button": "Anahtarla doğrula",
        "action": reverse("mfa_verify"),
    }, status=400 if error else 200)


def _enrollment_form(request, form, error=None):
    return render(request, "prototype/auth_form.html", {
        "form": form, "error": error, "heading": "Yönetici anahtar kaydı", "submit": "Devam et",
        "intro": "E-posta, şifre ve işletmenin verdiği tek kullanımlık kayıt kodunu girin.",
    }, status=400 if error else 200)


@sensitive_post_parameters("password", "code")
@never_cache
@require_http_methods(["GET", "POST"])
def enroll(request):
    if request.method == "POST" and "credential" in request.POST:
        state = request.session.pop("mfa_enroll", None)
        user = _admin(state["user"]) if _live(state) else None
        try:
            if user is None:
                raise identity.MfaError
            identity.register_credential(
                user, request.POST["credential"], state["challenge"], code_hash=state["code"],
            )
        except identity.MfaError:
            return _enrollment_form(request, EnrollmentForm(), ENROLL_FAILED)
        return redirect("login")  # Signing in proves the new key works.
    form = EnrollmentForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        address = request.META.get("REMOTE_ADDR", "")
        found = None
        if identity.throttle_allows("enroll-ip", address) and identity.throttle_allows("enroll-email", email):
            found = identity.check_enrollment(email, form.cleaned_data["password"], form.cleaned_data["code"])
        if found:
            user, code_hash = found
            options, challenge = webauthn_adapter.registration_options(user, identity.credential_ids(user))
            request.session["mfa_enroll"] = {
                "user": user.pk, "code": code_hash, "challenge": challenge,
                "expires": _now() + CEREMONY_SECONDS,
            }
            return render(request, "prototype/webauthn.html", {
                "heading": "Anahtarı kaydet", "intro": "Güvenlik anahtarınızı veya geçiş anahtarınızı ekleyin.",
                "options": options, "mode": "create", "button": "Anahtarı kaydet",
                "action": reverse("mfa_enroll"),
            })
        form.add_error(None, ENROLL_FAILED)
    return _enrollment_form(request, form)


def _fresh(request):
    return _now() - request.session.get("mfa_at", 0) < CEREMONY_SECONDS


def _keys_page(request, error=None):
    credentials = list(request.user.admin_credentials.order_by("pk"))
    context = {"active_page": "keys", "credentials": credentials, "error": error, "fresh": _fresh(request)}
    if context["fresh"]:
        offered = webauthn_adapter.registration_options(request.user, identity.credential_ids(request.user))
        context |= {"options": _offer(request, "mfa_add", offered), "mode": "create", "nickname": True,
                    "button": "Yeni anahtar ekle", "action": reverse("admin_keys")}
    else:
        offered = webauthn_adapter.authentication_options(identity.credential_ids(request.user))
        context |= {"options": _offer(request, "mfa_stepup", offered), "mode": "get",
                    "button": "Anahtarla doğrula", "action": reverse("admin_step_up")}
    return render(request, "prototype/admin_keys.html", context, status=400 if error else 200)


@admin_only
@require_http_methods(["GET", "POST"])
def keys(request):
    if request.method == "GET":
        return _keys_page(request)
    if not _fresh(request):
        raise PermissionDenied
    state = request.session.pop("mfa_add", None)
    try:
        if not _live(state):
            raise identity.MfaError
        identity.register_credential(
            request.user, request.POST.get("credential", ""), state["value"],
            session_credential=request.session.get("mfa_credential"),
            nickname=request.POST.get("nickname", ""),
        )
    except identity.MfaError:
        return _keys_page(request, KEY_FAILED)
    return redirect("admin_keys")


@admin_only
@require_POST
def step_up(request):
    key = _use_key(request, request.user, "mfa_stepup")
    if key is None:
        return _keys_page(request, KEY_FAILED)
    _remember(request, key)
    return redirect("admin_keys")


@admin_only
@require_POST
def remove_key(request, pk):
    if not _fresh(request):
        raise PermissionDenied
    try:
        if not identity.remove_credential(request.user, pk):
            raise Http404
    except identity.MfaError:
        return _keys_page(request, "Son anahtar silinemez.")
    if pk == request.session.get("mfa_credential"):  # This session ends with its key.
        logout(request)
        return redirect("login")
    return redirect("admin_keys")
