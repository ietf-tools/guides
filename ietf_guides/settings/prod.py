# Copyright The IETF Trust 2026, All Rights Reserved
import os
from email.utils import parseaddr
from .base import *  # noqa
# n.b., does _not_ import from .local


def _multiline_to_list(s):
    """Helper to split at newlines and convert to list"""
    return [item.strip() for item in s.split("\n") if item.strip()]


# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ["SECRET_KEY"]
assert not SECRET_KEY.startswith(
    "django-insecure"
)  # be sure we didn't get the dev secret

# GUIDES_EDIT_LINK_MAX_AGE_DAYS is how long an emailed edit link stays valid, in
# whole days. Optional: the default (3 weeks) comes from base.py.
_edit_link_max_age_days = os.environ.get("GUIDES_EDIT_LINK_MAX_AGE_DAYS", None)
if _edit_link_max_age_days is not None:
    EDIT_LINK_MAX_AGE_DAYS = int(_edit_link_max_age_days)
    if EDIT_LINK_MAX_AGE_DAYS <= 0:
        raise RuntimeError("GUIDES_EDIT_LINK_MAX_AGE_DAYS must be a positive integer")

# Limits on requests for emailed edit links (guides/ratelimit.py). Each is an
# optional positive integer; the defaults come from base.py.
#   GUIDES_LINK_REQUESTS_PER_RECIPIENT_PER_HOUR
#   GUIDES_LINK_REQUESTS_PER_CLIENT_PER_HOUR
#   GUIDES_LINK_REQUESTS_PER_DAY
for _name in (
    "LINK_REQUESTS_PER_RECIPIENT_PER_HOUR",
    "LINK_REQUESTS_PER_CLIENT_PER_HOUR",
    "LINK_REQUESTS_PER_DAY",
):
    _value = os.environ.get(f"GUIDES_{_name}", None)
    if _value is not None:
        if int(_value) <= 0:
            raise RuntimeError(f"GUIDES_{_name} must be a positive integer")
        globals()[_name] = int(_value)

# Production is only reached through Cloudflare, which always supplies
# CF-Connecting-IP, so a link request without it is logged at ERROR (see
# guides/ratelimit.py). The docker compose stack uses these settings too and has
# no Cloudflare in front of it: there, every link request logs that error.
LINK_REQUESTS_EXPECT_CF_CONNECTING_IP = True

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["EMAIL_HOST"]
EMAIL_PORT = int(os.environ["EMAIL_PORT"])
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "lead@guides.ietf.org")

_admins_str = os.environ.get("ADMINS", None)
if _admins_str is not None:
    ADMINS = [parseaddr(admin) for admin in _multiline_to_list(_admins_str)]
else:
    raise RuntimeError("ADMINS must be set")

# ALLOWED_HOSTS is a newline-separated list of allowed hosts
ALLOWED_HOSTS = _multiline_to_list(os.environ["ALLOWED_HOSTS"])

# CSRF_TRUSTED_ORIGINS is a newline-separated list of allowed hosts
CSRF_TRUSTED_ORIGINS = _multiline_to_list(os.environ["CSRF_TRUSTED_ORIGINS"])

DATABASES = {
    "default": {
        "NAME": os.environ["DB_NAME"],
        "HOST": os.environ["DB_HOST"],
        "PORT": os.environ["DB_PORT"],
        "ENGINE": "django.db.backends.postgresql",
        "USER": os.environ["DB_USER"],
        "PASSWORD": os.environ["DB_PASS"],
    },
}

# When running behind CloudFlare, X-Forwarded-Proto=https indicates the incoming
# connection was secure. Use that to decide whether to use http or https as the scheme
# when constructing absolute URLs instead of looking at the request.
# https://docs.djangoproject.com/en/5.0/ref/settings/#secure-proxy-ssl-header
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    #
    "loggers": {
        "django": {
            "handlers": ["console", "mail_admins"],
            "level": "INFO",
        },
        "guides": {
            "handlers": ["console"],
            "level": "INFO",
            # gunicorn.conf.py puts a handler on the root logger as well, so
            # letting these propagate would write every line twice. Alerts
            # count these lines.
            "propagate": False,
        },
    },
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
        "mail_admins": {
            "level": "ERROR",
            "class": "django.utils.log.AdminEmailHandler",
            "include_html": True,  # non-default
        },
    },
    "formatters": {
        "json": {
            "class": "ietf_guides.utils.log.JsonFormatter",
            "style": "{",
            "format": (
                "{asctime}{levelname}{message}{name}{pathname}{lineno}{funcName}"
                "{process}"
            ),
        },
    },
}
