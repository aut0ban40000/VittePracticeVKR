import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

from muiv.local_env import load_local_env

BASE_DIR = Path(__file__).resolve().parent.parent
load_local_env()

def enabled(name, default="0"):
    return os.environ.get(name, default) == "1"

LOCAL_MODE = enabled("DJANGO_LOCAL_MODE", "1")
DEBUG = LOCAL_MODE and enabled("DJANGO_DEBUG")
DEMO_MODE = enabled("MUIV_DEMO_MODE", "1" if LOCAL_MODE else "0")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if LOCAL_MODE and not SECRET_KEY:
    SECRET_KEY = "local-development-only-muiv-consult-not-for-deployment"
if not SECRET_KEY or (not LOCAL_MODE and len(SECRET_KEY) < 50):
    raise ImproperlyConfigured("Для размещения укажите DJANGO_SECRET_KEY длиной от 50 символов.")

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"] if LOCAL_MODE else []
ALLOWED_HOSTS += os.environ.get("DJANGO_ALLOWED_HOSTS", "").split()
CSRF_TRUSTED_ORIGINS = os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split()
if render_host := os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(render_host)
    CSRF_TRUSTED_ORIGINS.append("https://" + render_host)

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "admissions",
    "consultation",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "muiv.middleware.ResponseHeadersMiddleware",
]
if not LOCAL_MODE:
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "muiv.urls"
WSGI_APPLICATION = "muiv.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "muiv.context.navigation",
    ]},
}]

DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": os.environ.get("MUIV_SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
    "OPTIONS": {"timeout": 12, "transaction_mode": "IMMEDIATE"},
}}
database_url = os.environ.get("DATABASE_URL")
if database_url:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise ImproperlyConfigured("DATABASE_URL должен указывать на PostgreSQL.")
    database_options = {key: items[-1] for key, items in parse_qs(parsed.query).items()
                        if key in {"sslmode", "channel_binding", "connect_timeout"}}
    database_options.setdefault("sslmode", "require")
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": parsed.hostname,
        "PORT": parsed.port or 5432,
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "OPTIONS": database_options,
        "CONN_MAX_AGE": 0,
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "cabinet-entry"
LOGOUT_REDIRECT_URL = "home"

LANGUAGE_CODE = "ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
if not LOCAL_MODE:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 128 * 1024
MUIV_AUTHOR = os.environ.get("MUIV_AUTHOR", "").strip()
ASSISTANT_DAILY_LIMIT = 12
if not LOCAL_MODE:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
CSRF_FAILURE_VIEW = "muiv.pages.csrf_failure"
