"""Tests for the "Log in as Player / Admin" choice on the login page (F-01, BR-04)."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

PW = "Passw0rd-test"
User = get_user_model()


class RoleLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = User.objects.create_user("player@example.com", PW, display_name="Player")
        cls.admin = User.objects.create_user("admin@example.com", PW, display_name="Admin", is_staff=True)

    def post(self, email, role=None):
        data = {"username": email, "password": PW}
        if role is not None:
            data["role"] = role
        return self.client.post(reverse("login"), data)

    def test_login_page_offers_both_roles(self):
        r = self.client.get(reverse("login"))
        self.assertContains(r, 'value="player"')
        self.assertContains(r, 'value="admin"')

    def test_admin_can_log_in_as_admin(self):
        r = self.post("admin@example.com", "admin")
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_player_can_log_in_as_player(self):
        self.assertRedirects(self.post("player@example.com", "player"), reverse("dashboard"), fetch_redirect_response=False)

    def test_player_cannot_log_in_as_admin(self):
        r = self.post("player@example.com", "admin")
        self.assertContains(r, "not an administrator")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_must_choose_admin(self):
        r = self.post("admin@example.com", "player")
        self.assertContains(r, "administrator account")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_without_the_field_each_account_signs_in_by_its_own_role(self):
        self.assertRedirects(self.post("admin@example.com"), reverse("dashboard"), fetch_redirect_response=False)
        self.client.logout()
        self.assertRedirects(self.post("player@example.com"), reverse("dashboard"), fetch_redirect_response=False)

    def test_wrong_password_is_still_generic(self):
        r = self.client.post(reverse("login"), {"username": "admin@example.com", "password": "nope-nope1", "role": "admin"})
        self.assertContains(r, "Incorrect email or password")


class AdminDashboardLinkTests(TestCase):
    def test_admin_dashboard_links_to_django_admin_only_for_staff(self):
        admin = User.objects.create_user("boss@example.com", PW, display_name="Boss", is_staff=True)
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("admin_dashboard")), reverse("admin:index"))
        self.client.force_login(User.objects.create_user("p@example.com", PW, display_name="P"))
        self.assertNotEqual(self.client.get(reverse("admin_dashboard")).status_code, 200)
