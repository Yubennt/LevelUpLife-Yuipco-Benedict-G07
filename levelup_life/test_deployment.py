"""Tests for the deployment setup: database settings from .env, health check, static files, Render files."""
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .dbconfig import build_database_config

FULL = {
    "DB_NAME": "postgres", "DB_USER": "postgres.abcdefgh", "DB_PASSWORD": "s3cret pass",
    "DB_HOST": "aws-0-ap-southeast-1.pooler.supabase.com",
}


class DatabaseConfigTests(SimpleTestCase):
    def test_separate_variables_build_a_postgres_config_with_safe_defaults(self):
        cfg = build_database_config(FULL)
        self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(cfg["HOST"], FULL["DB_HOST"])
        self.assertEqual(cfg["USER"], "postgres.abcdefgh")
        self.assertEqual(cfg["PORT"], "5432")
        self.assertEqual(cfg["OPTIONS"]["sslmode"], "require")

    def test_password_with_special_characters_is_kept_exactly(self):
        cfg = build_database_config({**FULL, "DB_PASSWORD": "p@ss:w/rd#1 "})
        self.assertEqual(cfg["PASSWORD"], "p@ss:w/rd#1 ")

    def test_explicit_port_and_sslmode_are_used(self):
        cfg = build_database_config({**FULL, "DB_PORT": "6543", "DB_SSLMODE": "prefer"})
        self.assertEqual(cfg["PORT"], "6543")
        self.assertEqual(cfg["OPTIONS"]["sslmode"], "prefer")

    def test_database_url_still_works_for_older_env_files(self):
        cfg = build_database_config({"DATABASE_URL": "postgresql://u:p@db.example.com:5432/levelup"})
        self.assertEqual(cfg["HOST"], "db.example.com")
        self.assertEqual(cfg["NAME"], "levelup")

    def test_separate_variables_win_over_database_url(self):
        cfg = build_database_config({**FULL, "DATABASE_URL": "postgresql://u:p@other.example.com:5432/x"})
        self.assertEqual(cfg["HOST"], FULL["DB_HOST"])

    def test_sqlite_is_rejected(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "SQLite is not allowed"):
            build_database_config({"DATABASE_URL": "sqlite:///db.sqlite3"})

    def test_nothing_configured_explains_what_to_set(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "DB_HOST"):
            build_database_config({})

    def test_missing_variable_is_named_in_the_error(self):
        env = {k: v for k, v in FULL.items() if k != "DB_PASSWORD"}
        with self.assertRaisesMessage(ImproperlyConfigured, "DB_PASSWORD"):
            build_database_config(env)

    def test_bad_port_and_sslmode_are_rejected(self):
        with self.assertRaises(ImproperlyConfigured):
            build_database_config({**FULL, "DB_PORT": "abc"})
        with self.assertRaises(ImproperlyConfigured):
            build_database_config({**FULL, "DB_SSLMODE": "maybe"})


class HealthAndStaticTests(TestCase):
    def test_health_check_is_public_and_plain(self):
        r = self.client.get(reverse("healthz"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b"ok")

    def test_static_css_is_served_by_the_app_itself(self):
        r = self.client.get("/static/css/style.css")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/css", r["Content-Type"])
        self.assertIn(b":root", b"".join(r.streaming_content))

    def test_static_files_use_whitenoise_and_the_app_does_not_use_sqlite(self):
        self.assertIn("whitenoise.middleware.WhiteNoiseMiddleware", settings.MIDDLEWARE)
        self.assertIn("postgresql", settings.DATABASES["default"]["ENGINE"])


class RenderFilesTests(SimpleTestCase):
    def read(self, name):
        return Path(settings.BASE_DIR, name).read_text(encoding="utf-8")

    def test_render_blueprint_matches_the_app(self):
        yaml = self.read("render.yaml")
        for needle in ("healthCheckPath: /healthz/", "buildCommand: bash build.sh", "levelup_life.wsgi:application",
                       "key: SECRET_KEY", "key: DB_HOST", "key: DB_PASSWORD", "key: DB_SSLMODE"):
            self.assertIn(needle, yaml)
        self.assertNotRegex(yaml, r"DB_PASSWORD\n\s+value:")  # the password is never written into the file

    def test_build_script_collects_static_and_migrates(self):
        sh = self.read("build.sh")
        self.assertIn("collectstatic --no-input", sh)
        self.assertIn("migrate --no-input", sh)

    def test_requirements_include_the_production_server(self):
        reqs = self.read("requirements.txt")
        self.assertIn("gunicorn==", reqs)
        self.assertIn("whitenoise==", reqs)

    def test_env_example_lists_every_database_variable_and_no_real_secret(self):
        env = self.read(".env.example")
        for key in ("SECRET_KEY", "DEBUG", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS",
                    "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT", "DB_SSLMODE"):
            self.assertRegex(env, rf"(?m)^{key}=")
        self.assertIn("replace-with-a-secure-secret-key", env)
