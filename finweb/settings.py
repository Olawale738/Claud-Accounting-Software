"""Sage Pro - IFRS Accounting & ESG (Django settings).

Reworked: env-driven config, Anthropic AI integration, multi-currency, branding.
"""
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent


def _env(key, default=None):
    return os.environ.get(key, default)


SECRET_KEY = _env(
    "DJANGO_SECRET_KEY",
    "django-insecure-CHANGE-THIS-IN-PRODUCTION-very-long-random-string",
)
DEBUG = _env("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = _env("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,0.0.0.0").split(",")

APP_NAME = _env("APP_NAME", "Sage Pro - IFRS Accounting & ESG")
APP_TAGLINE = "IFRS-compliant accounting with ESG, ERP, CRM and AI built-in."

ANTHROPIC_API_KEY = _env("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = _env("ANTHROPIC_MODEL", "claude-sonnet-4-5")

INSTALLED_APPS = [
    "finreports.apps.FinreportsConfig",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "finweb.urls"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

WSGI_APPLICATION = "finweb.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE":   "django.db.backends.postgresql_psycopg2",
        "NAME":     _env("db_name",     "ocean_stream"),
        "USER":     _env("db_username", "ocean_user"),
        "PASSWORD": _env("db_password", "stream"),
        "HOST":     _env("db_hostname", "localhost"),
        "PORT":     _env("db_port",     "5433"),
        "OPTIONS":  {"options": "-c search_path=ocean_stream"},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATICFILES_DIRS = [os.path.join(BASE_DIR, "static", "images")]
