"""Optional monthly income and expense estimates; they never become wealth, movements or goals (FR-040, BR-021)."""

from django.db import IntegrityError, OperationalError, transaction

from finance_tracker.finance_rules import is_profile_review_due, parse_money_minor

from .goals import NO_ACCOUNT_MESSAGE
from .models import Account, FinancialProfile, UserSettings
from .services import UpdateError, _aware_utc, _busy_or_raise, _supported_currency, owner_today, require_owner, utc_now

INVALID_PROFILE_MESSAGE = "Profil bilgileri geçersiz."
STALE_PROFILE_MESSAGE = "Profil başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."
UNSUPPORTED_CURRENCY_MESSAGE = "Mevcut para birimi ayarları desteklenmiyor. Profil kaydedilmedi."


def parse_estimate(value, currency):
    """Minor units; blank text is unknown (None) and zero is a known estimate."""
    if isinstance(value, str) and not value.strip():
        return None
    try:
        return parse_money_minor(value, currency)
    except ValueError:
        raise UpdateError(
            "Sıfır veya pozitif bir tutar girin; ondalık için nokta kullanın, en fazla 2 ondalık basamak. "
            "Bilmiyorsanız boş bırakın."
        ) from None


def _profile_currency(owner):
    # The first account locks the currency for good, so it is read only after an account is seen (DEC-053).
    if not Account.objects.filter(owner=owner).exists():
        raise UpdateError(NO_ACCOUNT_MESSAGE)
    currency = _supported_currency(UserSettings.objects.filter(owner=owner).first())
    if currency is None:
        raise UpdateError(UNSUPPORTED_CURRENCY_MESSAGE)
    return currency


def _check_version(value, minimum):
    if type(value) is not int or value < minimum:
        raise UpdateError(INVALID_PROFILE_MESSAGE)


def _estimates(profile):
    return profile.income_minor, profile.expenses_minor


def save_profile(owner, *, expected_version, income, expenses, clock=utc_now):
    """Save both estimates and review them, also when they are unchanged; version 0 means no profile yet.

    A repeated submission finds its own values under a newer version and changes nothing.
    """
    require_owner(owner)
    _check_version(expected_version, 0)
    try:
        with transaction.atomic():
            currency = _profile_currency(owner)
            values = parse_estimate(income, currency), parse_estimate(expenses, currency)
            profile = FinancialProfile.objects.select_for_update().filter(owner=owner).first()
            version = profile.version if profile else 0
            if version != expected_version:
                if profile and _estimates(profile) == values:
                    return profile
                raise UpdateError(STALE_PROFILE_MESSAGE, "stale")
            profile = profile or FinancialProfile(owner=owner)
            profile.income_minor, profile.expenses_minor = values
            profile.updated_at = profile.reviewed_at = _aware_utc(clock)
            profile.version = version + 1
            profile.save()
            return profile
    except IntegrityError:
        # Another request may have made the first save. Query only after rollback.
        profile = FinancialProfile.objects.filter(owner=owner).first()
        if profile is None:
            raise
        if _estimates(profile) == values:
            return profile
        raise UpdateError(STALE_PROFILE_MESSAGE, "stale") from None
    except OperationalError as error:
        _busy_or_raise(error)


def confirm_profile(owner, *, expected_version, clock=utc_now):
    """Record that the saved estimates are still right; only the review time and the version change."""
    require_owner(owner)
    _check_version(expected_version, 1)
    try:
        with transaction.atomic():
            profile = FinancialProfile.objects.select_for_update().filter(owner=owner).first()
            if profile is None or _estimates(profile) == (None, None):
                raise UpdateError("Onaylanacak bir tahmin yok. Önce gelir veya gider tahmini girin.")
            _profile_currency(owner)  # the page cannot show the amounts, so they cannot be confirmed either
            if profile.version != expected_version:
                # A save writes both times equal, so they differ only after a confirm: this one was sent twice.
                if profile.version == expected_version + 1 and profile.reviewed_at != profile.updated_at:
                    return profile
                raise UpdateError(STALE_PROFILE_MESSAGE, "stale")
            profile.reviewed_at = _aware_utc(clock)
            profile.version += 1
            profile.save(update_fields=["reviewed_at", "version"])
            return profile
    except OperationalError as error:
        _busy_or_raise(error)


def profile_summary(owner, *, today):
    """Saved estimates in minor units, None when unknown; the whole result is None without a profile."""
    require_owner(owner)
    profile = FinancialProfile.objects.filter(owner=owner).first()
    if profile is None:
        return None
    income, expenses = _estimates(profile)
    reviewed_on = owner_today(UserSettings.objects.filter(owner=owner).first(), profile.reviewed_at)
    return {
        "income_minor": income, "expenses_minor": expenses,
        "surplus_minor": None if income is None or expenses is None else income - expenses,
        "reviewed_on": reviewed_on,
        # Without any estimate there is nothing to review.
        "review_due": (income, expenses) != (None, None) and is_profile_review_due(reviewed_on, today),
        "version": profile.version,
    }
