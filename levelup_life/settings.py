"""
Django settings for LevelUp Life.

Secrets and database credentials are read from a local ".env" file
(see ".env.example"). The project requires PostgreSQL / Supabase.
On Render the same names are set as environment variables (see render.yaml).
"""
import os
import warnings
from datetime import timedelta
from pathlib import Path

from django.contrib.messages import constants as message_constants
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from .dbconfig import build_database_config

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_first(*names, default=""):
    """First variable that is set and not empty. The short names (SECRET_KEY, DEBUG, ...) are the documented
    ones; the older DJANGO_* names keep working so an existing .env does not break."""
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip() != "":
            return value.strip()
    return default


def env_list(*names, default=""):
    return [item.strip() for item in env_first(*names, default=default).split(",") if item.strip()]


# True when running on Render (Render sets RENDER=true and RENDER_EXTERNAL_HOSTNAME for web services).
ON_RENDER = env_bool("RENDER", False)
RENDER_HOST = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()

# --- Core ---------------------------------------------------------------
SECRET_KEY = env_first("SECRET_KEY", "DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "SECRET_KEY is not set. Copy .env.example to .env and fill it in."
    )

DEBUG = env_first("DEBUG", "DJANGO_DEBUG", default="False").lower() in {"1", "true", "yes", "on"}

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "DJANGO_ALLOWED_HOSTS", default="localhost,127.0.0.1")
if RENDER_HOST and RENDER_HOST not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_HOST)

# Origins allowed to send POST requests over HTTPS, e.g. https://levelup-life.onrender.com
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")
if RENDER_HOST and f"https://{RENDER_HOST}" not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOST}")

# --- Apps ---------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",  # failed-login lockout (BR-03)
    "accounts",
    "habits",
    "gamification",
    "dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves the CSS/JS in production (Render)
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.UserTimezoneMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",  # must be last
]

ROOT_URLCONF = "levelup_life.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "dashboard.context_processors.level_notifications",
            ],
        },
    },
]

WSGI_APPLICATION = "levelup_life.wsgi.application"

# --- Database (PostgreSQL / Supabase only) -------------------------------
# DB_NAME / DB_USER / DB_PASSWORD / DB_HOST / DB_PORT / DB_SSLMODE (or the older DATABASE_URL): see dbconfig.py.
DATABASES = {"default": build_database_config(os.environ)}

# --- Auth ---------------------------------------------------------------
# Custom user model with email as the login field (SDD 4.1). Supabase Auth is NOT used.
AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # enforces the lockout; must be first
    "django.contrib.auth.backends.ModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
     "OPTIONS": {"user_attributes": ("email", "display_name")}},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},                                   # BR-02: at least 8 characters
    {"NAME": "accounts.validators.LetterAndNumberValidator"},         # BR-02: a letter and a number
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

# BR-03: lock an account for 15 minutes after 5 consecutive failed logins.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = ["username"]          # lock the account (email), not the IP address
AXES_USERNAME_FORM_FIELD = "username"           # Django passes the login to backends as "username"
AXES_USERNAME_CALLABLE = "accounts.utils.axes_username"
AXES_RESET_ON_SUCCESS = True                    # only *consecutive* failures count
AXES_LOCKOUT_TEMPLATE = "registration/locked.html"
# BR-03 locks the *account*, so we deliberately lock by email only. The trade-off (someone can deliberately
# trigger a 15-minute lock on another person's account) is documented in the README.
SILENCED_SYSTEM_CHECKS = ["axes.W006"]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# --- i18n ---------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"  # each user has their own time_zone (activated by middleware)
USE_I18N = True
USE_TZ = True

# --- Static -----------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# WhiteNoise serves static files itself, so CSS/JS also load with DEBUG=False (production and error-page previews).
# On Render the files get content hashes (long-lived caching); elsewhere plain compressed storage needs no collectstatic.
WHITENOISE_USE_FINDERS = True
# staticfiles/ only exists after collectstatic (done on deploy); finders cover local runs, so the warning is noise.
warnings.filterwarnings("ignore", message="No directory at")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if (ON_RENDER and not DEBUG)
        else "whitenoise.storage.CompressedStaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Map Django message levels to the CSS class names used in the templates.
MESSAGE_TAGS = {message_constants.ERROR: "error"}

# --- Security headers and cookie hardening ---
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# PD3: HTTPS-only settings are switched on from .env (DJANGO_HTTPS=True) once the site is served over HTTPS,
# so local http://127.0.0.1 development and the test suite keep working.
# On Render HTTPS is always on, so it is enabled automatically there.
HTTPS_ENABLED = env_first("HTTPS", "DJANGO_HTTPS", default=str(ON_RENDER)).lower() in {"1", "true", "yes", "on"}
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SECURE_SSL_REDIRECT = HTTPS_ENABLED
SECURE_HSTS_SECONDS = 31536000 if HTTPS_ENABLED else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = HTTPS_ENABLED
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]  # Render's health check calls this over plain HTTP inside its network
if HTTPS_ENABLED:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
