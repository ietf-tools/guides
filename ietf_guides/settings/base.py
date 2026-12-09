# Copyright The IETF Trust 2019-2026, All Rights Reserved
import os

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALLOWED_HOSTS = []

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'bootstrap3',
    'guides.apps.GuidesConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'ietf_guides.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR+"/templates"],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'ietf_guides.wsgi.application'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/1.11/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/1.11/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'static')

LOGOUT_REDIRECT_URL = '/'
LOGIN_REDIRECT_URL = '/'

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# How long an emailed edit link (guides.views.edit_info) stays valid, in days.
# Production may override this from the environment; see prod.py.
EDIT_LINK_MAX_AGE_DAYS = 21

# Limits on the emailed edit links (guides/ratelimit.py). Production may override
# each of these from the environment; see prod.py.
#
# Mails sent to one address in an hour. Further requests for that address get
# the normal "check your email" page but no mail.
LINK_REQUESTS_PER_RECIPIENT_PER_HOUR = 3
# Requests accepted from one client network in an hour. Further ones get a 429.
LINK_REQUESTS_PER_CLIENT_PER_HOUR = 20
# Mails sent in a day to everyone together. Further requests get a 429, and the
# refusal is logged at ERROR. The busiest day for one of the two forms in the
# 90 days to December 2026 was under 10 requests, so this is several times
# normal use.
LINK_REQUESTS_PER_DAY = 50
# Whether every link request should carry Cloudflare's CF-Connecting-IP header.
# Where it should, one that does not is logged at ERROR. Production turns this
# on; see prod.py.
LINK_REQUESTS_EXPECT_CF_CONNECTING_IP = False
