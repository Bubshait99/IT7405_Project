"""
Django settings for the GarageDesk project (IT7405 individual project).

Notes for the report
--------------------
* The database is MongoDB, reached through Djongo (a SQL-to-MongoDB
  connector that lets the normal Django ORM / admin / ModelForms work on
  MongoDB documents).
* The MongoDB connection string is read from the MONGO_URI environment
  variable, falling back to a local server, so no machine-specific values
  are hard-coded.
* All file paths are built from BASE_DIR with pathlib, so the project runs
  unchanged on Windows, macOS and Linux.
"""

import os
from pathlib import Path

# Project root folder (the folder that contains manage.py).
BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Security / debug
# ---------------------------------------------------------------------------
# A development key is provided as a default so the project runs out of the
# box; set DJANGO_SECRET_KEY in the environment for any real deployment.
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'dev-only-insecure-key-change-me-0b7c1f2e9a4d4e6f8a1b3c5d7e9f0a2b',
)

DEBUG = os.environ.get('DJANGO_DEBUG', 'True').lower() in ('1', 'true', 'yes')

ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    # Our single application: customers, vehicles, job cards and invoices.
    'workshop.apps.WorkshopConfig',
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

ROOT_URLCONF = 'garagedesk.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # Project-wide templates (base.html lives here).
        'DIRS': [BASE_DIR / 'templates'],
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

WSGI_APPLICATION = 'garagedesk.wsgi.application'


# ---------------------------------------------------------------------------
# Database: MongoDB through Djongo
# ---------------------------------------------------------------------------
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017')
MONGO_DB_NAME = os.environ.get('MONGO_DB_NAME', 'garagedesk_db')

DATABASES = {
    'default': {
        'ENGINE': 'djongo',
        'NAME': MONGO_DB_NAME,
        # ENFORCE_SCHEMA=False keeps MongoDB's flexible schema: documents may
        # miss optional fields (e.g. invoice) without Djongo raising errors.
        'ENFORCE_SCHEMA': False,
        'CLIENT': {
            'host': MONGO_URI,
        },
    }
}

# Djongo works best with the classic integer AutoField primary key.
DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'


# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# ---------------------------------------------------------------------------
# Internationalisation (Bahrain)
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'en-gb'
TIME_ZONE = 'Asia/Bahrain'
USE_I18N = True
USE_L10N = True
# Naive local datetimes are stored. This avoids timezone conversion problems
# inside Djongo's embedded documents and is fine for a single-site workshop.
USE_TZ = False


# ---------------------------------------------------------------------------
# Static files (Bootstrap is served locally so the demo works offline)
# ---------------------------------------------------------------------------
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Bootstrap 5 alert classes for the messages framework.
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {
    message_constants.DEBUG: 'secondary',
    message_constants.INFO: 'info',
    message_constants.SUCCESS: 'success',
    message_constants.WARNING: 'warning',
    message_constants.ERROR: 'danger',
}


# ---------------------------------------------------------------------------
# Business settings
# ---------------------------------------------------------------------------
# Bahrain standard VAT rate (10% since 1 January 2022). Used when an invoice
# is generated for a completed job card.
VAT_RATE = 0.10
CURRENCY = 'BHD'
WORKSHOP_NAME = 'GarageDesk Auto Workshop'
WORKSHOP_ADDRESS = 'Building 123, Road 4501, Block 945, Sitra, Kingdom of Bahrain'
WORKSHOP_PHONE = '+973 1700 0000'
WORKSHOP_VAT_NO = '200000000000003'
