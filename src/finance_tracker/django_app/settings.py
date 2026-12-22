"""Compatible development entrypoint: private, synthetic, loopback SQLite only."""

import os

from .configuration import price_provider, prototype_database, read_secret
from .settings_common import *  # Shared framework settings, never release inputs.

SECRET_KEY = read_secret(os.environ, "FINANCE_TRACKER_DJANGO_SECRET_KEY", minimum=50)
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": prototype_database()}}
SESSION_COOKIE_SECURE = False  # Guarded loopback HTTP development only.
CSRF_COOKIE_SECURE = False
# An RP ID cannot be an IP address: use the Admin pages at http://localhost:8000.
WEBAUTHN_RP_ID = "localhost"
WEBAUTHN_ORIGIN = "http://localhost:8000"
PRICE_PROVIDER = price_provider(os.environ, "FINANCE_TRACKER_PRICE_PROVIDER")
