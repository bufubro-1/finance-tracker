"""Settings for the real-PostgreSQL tests only; the database is a disposable one made by conftest."""

import os

from finance_tracker.django_app.settings_common import *  # noqa: F403

SECRET_KEY = "synthetic-test-key-no-live-credentials-" * 2
ALLOWED_HOSTS = ["127.0.0.1"]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql", "NAME": os.environ["FT_PG_DB"],
    "HOST": os.environ["FINANCE_TRACKER_TEST_POSTGRES_HOST"], "PORT": os.environ["FINANCE_TRACKER_TEST_POSTGRES_PORT"],
    "USER": os.environ["FINANCE_TRACKER_TEST_POSTGRES_USER"], "PASSWORD": os.environ["FINANCE_TRACKER_TEST_POSTGRES_PASSWORD"],
}}
