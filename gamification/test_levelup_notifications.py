"""PD3 tests for ISS-01: persistent level-up notifications (one per level reached)."""
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from habits.models import Habit

from .models import Level, LevelUpNotification
from .services import complete_habit, undo_completion

User = get_user_model()
PW = "Str0ng-pass-123"


def make_user(email, **kw):
    return User.objects.create_user(email=email, password=PW, display_name=kw.pop("display_name", "Player"), **kw)


class LevelUpNotificationServiceTests(TestCase):
    def setUp(self):
        self.user = make_user("p@example.com")
        self.habit = Habit.objects.create(user=self.user, title="Run", difficulty="HARD")

    def _almost_level_2(self):
        # level 2 needs 100 XP (50 * 2 * 1); leave the player 10 XP short of it
        User.objects.filter(pk=self.user.pk).update(total_xp=70)
        self.user.refresh_from_db()

    def test_valid_level_up_creates_exactly_one_notification(self):
        self._almost_level_2()
        result = complete_habit(self.user, self.habit.pk)
        self.assertEqual([lvl.level_number for lvl in result.levels_gained], [2])
        notes = LevelUpNotification.objects.filter(user=self.user)
        self.assertEqual(notes.count(), 1)
        self.assertEqual(notes.first().level_id, 2)
        self.assertIsNone(notes.first().read_at)

    def test_completion_without_level_up_creates_no_notification(self):
        complete_habit(self.user, self.habit.pk)  # 30 XP, still level 1
        self.assertEqual(LevelUpNotification.objects.count(), 0)

    def test_undo_and_recomplete_does_not_duplicate_notification(self):
        self._almost_level_2()
        result = complete_habit(self.user, self.habit.pk)
        undo_completion(self.user, result.completion.pk)
        complete_habit(self.user, self.habit.pk)
        self.assertEqual(LevelUpNotification.objects.filter(user=self.user, level_id=2).count(), 1)

    def test_database_rejects_duplicate_user_level(self):
        LevelUpNotification.objects.create(user=self.user, level=Level.objects.get(pk=2))
        with self.assertRaises(IntegrityError), transaction.atomic():
            LevelUpNotification.objects.create(user=self.user, level=Level.objects.get(pk=2))


class NotificationBellTests(TestCase):
    """The small bell in the top bar (SDD F-09, BR-06, BR-20). There is no separate notifications page."""

    def setUp(self):
        self.user = make_user("p@example.com")
        self.other = make_user("o@example.com")
        self.admin = make_user("a@example.com", is_staff=True)
        self.mine = LevelUpNotification.objects.create(user=self.user, level=Level.objects.get(pk=2))
        self.theirs = LevelUpNotification.objects.create(user=self.other, level=Level.objects.get(pk=3))

    def test_there_is_no_standalone_notifications_page(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/notifications/").status_code, 404)

    def test_bell_shows_only_the_players_own_level_ups_and_an_unread_count(self):
        self.client.force_login(self.user)
        html = self.client.get(reverse("user_dashboard")).content.decode()
        self.assertIn('id="bell-toggle"', html)
        self.assertIn('class="badge">1<', html)
        self.assertIn("Level 2", html)
        self.assertNotIn("Level 3", html)            # another player's notification stays private (BR-06)

    def test_bell_is_on_player_pages_but_not_for_admins_or_visitors(self):
        self.assertNotContains(self.client.get(reverse("login")), 'id="bell-toggle"')
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(reverse("admin_dashboard")), 'id="bell-toggle"')
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("habit_list")), 'id="bell-toggle"')

    def test_empty_bell_says_so_and_has_no_badge(self):
        LevelUpNotification.objects.filter(user=self.user).delete()
        self.client.force_login(self.user)
        html = self.client.get(reverse("user_dashboard")).content.decode()
        self.assertIn("No level-ups yet", html)
        self.assertNotIn('class="badge"', html)

    def test_mark_all_read_clears_own_unread_only_and_returns_to_the_page(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("notifications_mark_read"), {"next": reverse("habit_list")})
        self.assertRedirects(r, reverse("habit_list"))
        self.mine.refresh_from_db(); self.theirs.refresh_from_db()
        self.assertIsNotNone(self.mine.read_at)
        self.assertIsNone(self.theirs.read_at)       # nobody else's record is touched
        self.assertNotContains(self.client.get(reverse("user_dashboard")), 'class="badge"')

    def test_mark_read_ignores_a_redirect_outside_the_site(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("notifications_mark_read"), {"next": "https://evil.example/x"})
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil.example", r["Location"])

    def test_mark_read_is_post_only_needs_login_and_needs_csrf(self):
        from django.test import Client
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("notifications_mark_read")).status_code, 405)
        anon = Client()
        r = anon.post(reverse("notifications_mark_read"))
        self.assertIn(reverse("login"), r["Location"])
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(reverse("notifications_mark_read")).status_code, 403)
        self.mine.refresh_from_db()
        self.assertIsNone(self.mine.read_at)

    def test_admin_cannot_use_the_players_mark_read_endpoint(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("notifications_mark_read"))
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)
        self.mine.refresh_from_db()
        self.assertIsNone(self.mine.read_at)
