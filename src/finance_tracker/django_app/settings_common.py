"""Shared Django presentation/identity settings; no storage or secret defaults."""

DEBUG = False
# DEC-034: each entrypoint names its own WebAuthn relying party; the system check refuses these blanks.
WEBAUTHN_RP_ID = ""
WEBAUTHN_ORIGIN = ""
PRICE_PROVIDER = ""  # DEC-052: no price is fetched unless an entrypoint names the provider.
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.staticfiles", "finance_tracker.django_app.identity",
    "finance_tracker.django_app",
]
MIDDLEWARE = [
    # Outermost: every response is private, also error pages and Django's own forms. Static files do not pass here.
    "django.views.decorators.cache.never_cache",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "finance_tracker.django_app.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "finance_tracker.django_app.admin_views.navigation",
        "finance_tracker.django_app.context_processors.notifications",
    ]},
}]
AUTH_USER_MODEL = "identity.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "finance_tracker.django_app.identity.validators." + name} for name in (
        "UserAttributeSimilarityValidator", "MinimumLengthValidator",
        "CommonPasswordValidator", "NumericPasswordValidator",
    )
]
PASSWORD_RESET_TIMEOUT = 60 * 60  # Owner-approved 2026-12-07 (DEC-031).
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "tr"
STATIC_URL = "/static/"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
EMAIL_TIMEOUT = 15  # seconds, DEC-056; password reset mail too
# Blank keeps report reminders off (DEC-056); the dummy backend cannot decide that, because it reports success.
REMINDER_EMAIL_FROM = ""
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# DEC-036, owner decision 2026-12-09: browser-close sessions (unchecked User, every Admin) idle out
# after 12 hours; "Beni hatırla" extends a User session to the 30-day idle limit.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 12 * 60 * 60
REMEMBER_SESSION_AGE = 30 * 24 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True  # renews the idle window of both session kinds on each visit
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "finance_tracker.django_app.views.csrf_failure"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Emit operational metadata only: no request, environment, SQL or exception text.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"private": {
        "()": "finance_tracker.django_app.configuration.MetadataFormatter",
    }},
    "handlers": {"private_console": {
        "class": "logging.StreamHandler", "formatter": "private",
    }},
    "root": {"handlers": ["private_console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["private_console"], "level": "INFO", "propagate": False},
        "django.server": {"handlers": ["private_console"], "level": "INFO", "propagate": False},
        "finance_tracker": {"handlers": ["private_console"], "level": "INFO", "propagate": False},
    },
}
