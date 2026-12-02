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


class NotificationViewTests(TestCase):
    def setUp(self):
        self.user = make_user("p@example.com")
        self.other = make_user("o@example.com")
        self.admin = make_user("a@example.com", is_staff=True)
        self.mine = LevelUpNotification.objects.create(user=self.user, level=Level.objects.get(pk=2))
        self.theirs = LevelUpNotification.objects.create(user=self.other, level=Level.objects.get(pk=3))

    def test_login_required(self):
        for name in ("notifications", "notifications_mark_read"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse("login"), r["Location"])

    def test_list_shows_only_own_notifications(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse("notifications"))
        self.assertContains(r, "You reached level 2")
        self.assertNotContains(r, "You reached level 3")

    def test_mark_read_requires_post_and_only_touches_own_rows(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("notifications_mark_read")).status_code, 405)
        self.mine.refresh_from_db()
        self.assertIsNone(self.mine.read_at)
        r = self.client.post(reverse("notifications_mark_read"))
        self.assertRedirects(r, reverse("notifications"))
        self.mine.refresh_from_db(); self.theirs.refresh_from_db()
        self.assertIsNotNone(self.mine.read_at)
        self.assertIsNone(self.theirs.read_at)  # another player's record is untouched

    def test_admin_is_blocked_from_player_notifications(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("notifications"))
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)

    def test_dashboard_announces_unread_level_up(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("user_dashboard")), "1 new level-up notification")
