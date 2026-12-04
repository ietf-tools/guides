# Copyright The IETF Trust 2026, All Rights Reserved
#
# Tests against PostgreSQL, as production runs. Self-contained: does NOT import
# .local, so it works on a fresh checkout and in CI. Everything comes from the
# environment, with defaults that suit the devcontainer's pgdb service.
import os

from .base import *  # noqa

SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-test-only")
HASHSALT = os.environ.get("HASHSALT", "test")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "lead@guides.example.org")

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "guides"),
        "USER": os.environ.get("DB_USER", "guides"),
        "PASSWORD": os.environ.get("DB_PASS", "abcd1234"),
        "HOST": os.environ.get("DB_HOST", "pgdb"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }
}
