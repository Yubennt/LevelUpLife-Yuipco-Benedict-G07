"""PD3 tests: security settings, CSRF failure page, safe template output, standard features still work."""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

User = get_user_model()
PW = "Str0ng-pass-123"


class TemplateSafetyTests(TestCase):
    def test_no_safe_filter_or_autoescape_off_in_templates(self):
        offenders = []
        for path in Path(settings.BASE_DIR, "templates").rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            if re.search(r"\|\s*safe\b|autoescape\s+off|mark_safe", text):
                offenders.append(path.name)
        self.assertEqual(offenders, [])

    def test_register_page_renders_password_rules_as_html_list_not_escaped_text(self):
        r = self.client.get(reverse("register"))
        self.assertContains(r, "<li>Your password must contain at least 8 characters.</li>", html=True)
        self.assertNotContains(r, "&lt;ul&gt;")


class CsrfAndSettingsTests(TestCase):
    def test_csrf_failure_shows_friendly_page_and_changes_nothing(self):
        user = User.objects.create_user(email="p@example.com", password=PW, display_name="P")
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        r = client.post(reverse("profile_edit"), {"display_name": "Hacked", "time_zone": "UTC"})
        self.assertContains(r, "That form expired", status_code=403)
        self.assertNotContains(r, "Traceback", status_code=403)
        user.refresh_from_db()
        self.assertEqual(user.display_name, "P")

    def test_debug_and_secret_come_from_the_environment_not_the_code(self):
        source = Path(settings.BASE_DIR, "levelup_life", "settings.py").read_text(encoding="utf-8")
        self.assertIn('env_first("SECRET_KEY"', source)
        self.assertIn('env_first("DEBUG"', source)
        self.assertNotRegex(source, r"SECRET_KEY\s*=\s*['\"]")
        self.assertNotRegex(source, r"DEBUG\s*=\s*True")

    def test_env_file_is_git_ignored(self):
        ignore = Path(settings.BASE_DIR, ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".env", [line.strip() for line in ignore])

    def test_session_cookie_is_httponly_and_samesite(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(settings.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")


class StandardFeaturesStillWorkTests(TestCase):
    def test_register_login_profile_logout_flow(self):
        r = self.client.post(reverse("register"), {
            "email": "new@example.com", "display_name": "New", "password1": PW, "password2": PW})
        self.assertRedirects(r, reverse("login"))
        r = self.client.post(reverse("login"), {"username": "new@example.com", "password": PW})
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("profile")), "New")
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)  # session ended

    def test_invalid_registration_is_rejected_server_side(self):
        r = self.client.post(reverse("register"), {
            "email": "not-an-email", "display_name": "   ", "password1": "short", "password2": "different"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email="not-an-email").exists())

    def test_user_cannot_see_another_users_profile_by_url(self):
        alice = User.objects.create_user(email="a@example.com", password=PW, display_name="Alice")
        User.objects.create_user(email="b@example.com", password=PW, display_name="Bob")
        self.client.force_login(alice)
        r = self.client.get(reverse("profile"))
        self.assertContains(r, "Alice")
        self.assertNotContains(r, "Bob")
