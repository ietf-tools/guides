# Copyright The IETF Trust 2019-2026, All Rights Reserved
# Quick SQLite settings for local test runs; needs a local.py (for SECRET_KEY etc).
# Deliberately NOT named test*.py: Django's test discovery imports any module
# matching that pattern, and this one fails to import without a local.py.
from .base import *
from .local import *

EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.path.join(BASE_DIR, 'db.sqlite3'),
    }
}