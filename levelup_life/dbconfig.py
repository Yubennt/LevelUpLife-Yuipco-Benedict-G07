"""Build Django's DATABASES entry from environment variables.

Two styles are supported (the project requires PostgreSQL; Supabase is used only as hosted PostgreSQL, SDD 1.2):

  1. Separate variables (recommended, see .env.example):
         DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT (default 5432), DB_SSLMODE (default "require")
  2. One connection string, kept for older .env files:
         DATABASE_URL=postgresql://user:password@host:5432/dbname

If DB_HOST is set the separate variables win; otherwise DATABASE_URL is used.
"""
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

SSL_MODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
REQUIRED = ("DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST")


def build_database_config(env, conn_max_age=600):
    host = (env.get("DB_HOST") or "").strip()
    url = (env.get("DATABASE_URL") or "").strip()

    if host:
        missing = [name for name in REQUIRED if not (env.get(name) or "").strip()]
        if missing:
            raise ImproperlyConfigured(
                "Database settings are incomplete. Missing: " + ", ".join(missing) + ". See .env.example."
            )
        port = (env.get("DB_PORT") or "5432").strip()
        if not port.isdigit():
            raise ImproperlyConfigured("DB_PORT must be a number, for example 5432.")
        sslmode = (env.get("DB_SSLMODE") or "require").strip().lower()
        if sslmode not in SSL_MODES:
            raise ImproperlyConfigured("DB_SSLMODE must be one of: " + ", ".join(sorted(SSL_MODES)) + ".")
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env["DB_NAME"].strip(),
            "USER": env["DB_USER"].strip(),
            "PASSWORD": env["DB_PASSWORD"],  # not stripped: a password may legitimately start or end with a space
            "HOST": host,
            "PORT": port,
            "CONN_MAX_AGE": conn_max_age,
            "OPTIONS": {"sslmode": sslmode},
        }

    if url:
        if not url.startswith(("postgres://", "postgresql://")):
            raise ImproperlyConfigured("DATABASE_URL must be a PostgreSQL / Supabase URL. SQLite is not allowed.")
        return dj_database_url.parse(url, conn_max_age=conn_max_age)

    raise ImproperlyConfigured(
        "No database is configured. Set DB_NAME, DB_USER, DB_PASSWORD and DB_HOST in .env "
        "(or DATABASE_URL). See .env.example."
    )
