from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from gamification.services import complete_habit
from habits.models import Habit, HabitCompletion

User = get_user_model()
PW = "Str0ng-pass-123"


def make_user(email="p@example.com", **kw):
    kw.setdefault("display_name", "Pat")
    return User.objects.create_user(email=email, password=PW, **kw)


class CompleteUndoViewTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.other = make_user("o@example.com")
        self.client.force_login(self.user)
        self.habit = Habit.objects.create(user=self.user, title="Run", difficulty="MEDIUM")
        self.theirs = Habit.objects.create(user=self.other, title="Theirs")

    def complete(self, habit=None, **extra):
        return self.client.post(reverse("habit_complete", args=[(habit or self.habit).pk]), extra, follow=True)

    def test_complete_awards_xp_and_shows_on_dashboard(self):
        r = self.complete(next=reverse("user_dashboard"))
        self.assertRedirects(r, reverse("user_dashboard"))
        self.assertContains(r, "+20 XP")
        self.assertContains(r, "Streak: 1")
        self.assertContains(r, "Done this day")
        u = User.objects.get(pk=self.user.pk)
        self.assertEqual(u.total_xp, 20)
        c = HabitCompletion.objects.get()
        self.assertEqual((c.user, c.habit, c.xp_earned), (self.user, self.habit, 20))

    def test_second_completion_in_same_period_is_rejected_with_message(self):
        self.complete()
        r = self.complete()
        self.assertContains(r, "already completed")
        self.assertEqual(User.objects.get(pk=self.user.pk).total_xp, 20)

    def test_level_up_message(self):
        User.objects.filter(pk=self.user.pk).update(total_xp=95)
        self.assertContains(self.complete(), "Level up! You reached level 2: Apprentice.")

    def test_get_is_not_allowed_and_anonymous_is_redirected(self):
        url = reverse("habit_complete", args=[self.habit.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertRedirects(self.client.post(url), f"{reverse('login')}?next={url}")
        self.assertFalse(HabitCompletion.objects.exists())

    def test_br06_cannot_complete_another_users_habit(self):
        r = self.client.post(reverse("habit_complete", args=[self.theirs.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertFalse(HabitCompletion.objects.exists())

    def test_inactive_habit_cannot_be_completed(self):
        self.habit.is_active = False
        self.habit.save()
        self.assertContains(self.complete(), "inactive")
        self.assertFalse(HabitCompletion.objects.exists())

    def test_note_is_validated_and_saved(self):
        self.assertContains(self.complete(note="x" * 256), "at most 255 characters")
        self.assertFalse(HabitCompletion.objects.exists())
        self.complete(note="5 km")
        self.assertEqual(HabitCompletion.objects.get().note, "5 km")

    def test_next_parameter_cannot_redirect_off_site(self):
        r = self.client.post(reverse("habit_complete", args=[self.habit.pk]), {"next": "https://evil.example/"})
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)

    def test_undo_removes_completion_and_xp(self):
        self.complete()
        c = HabitCompletion.objects.get()
        r = self.client.post(reverse("completion_undo", args=[c.pk]), follow=True)
        self.assertContains(r, "undone")
        self.assertEqual(User.objects.get(pk=self.user.pk).total_xp, 0)
        self.assertFalse(HabitCompletion.objects.exists())

    def test_undo_someone_elses_completion_is_refused(self):
        complete_habit(self.other, self.theirs.pk)
        c = HabitCompletion.objects.get()
        r = self.client.post(reverse("completion_undo", args=[c.pk]), follow=True)
        self.assertContains(r, "could not be found")
        self.assertTrue(HabitCompletion.objects.filter(pk=c.pk).exists())
        self.assertEqual(User.objects.get(pk=self.other.pk).total_xp, 10)

    def test_undo_of_an_older_completion_is_refused(self):
        from datetime import timedelta

        from django.utils import timezone

        complete_habit(self.user, self.habit.pk, now=timezone.now() - timedelta(days=2))
        c = HabitCompletion.objects.get()
        r = self.client.post(reverse("completion_undo", args=[c.pk]), follow=True)
        self.assertContains(r, "day it was logged")
        self.assertEqual(User.objects.get(pk=self.user.pk).total_xp, 20)

    def test_detail_page_shows_streak_history_and_todays_undo(self):
        self.complete()
        r = self.client.get(reverse("habit_detail", args=[self.habit.pk]))
        self.assertContains(r, "Recent completions")
        self.assertContains(r, "+20")
        self.assertContains(r, "Undo")
        self.assertEqual((r.context["current_streak"], r.context["longest_streak"], r.context["completion_count"]), (1, 1, 1))

    def test_frequency_is_locked_once_a_habit_has_history(self):
        self.complete()
        r = self.client.post(reverse("habit_edit", args=[self.habit.pk]), {
            "title": "Run", "description": "", "frequency": "WEEKLY", "difficulty": "MEDIUM", "reminder_time": "", "tags": ""})
        self.assertEqual(r.status_code, 302)
        self.habit.refresh_from_db()
        self.assertEqual(self.habit.frequency, "DAILY")

    def test_deleting_a_habit_keeps_its_history_and_xp_br11(self):
        self.complete()
        self.client.post(reverse("habit_delete", args=[self.habit.pk]))
        self.assertEqual(HabitCompletion.objects.count(), 1)
        self.assertEqual(User.objects.get(pk=self.user.pk).total_xp, 20)


class UserDashboardTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def test_empty_state(self):
        r = self.client.get(reverse("user_dashboard"))
        self.assertContains(r, "No active habits yet")
        self.assertContains(r, "0/0")

    def test_lists_only_own_active_habits_with_progress(self):
        a = Habit.objects.create(user=self.user, title="Read", difficulty="EASY")
        Habit.objects.create(user=self.user, title="Paused", is_active=False)
        Habit.objects.create(user=make_user("o@example.com"), title="Theirs")
        complete_habit(self.user, a.pk)
        r = self.client.get(reverse("user_dashboard"))
        self.assertContains(r, "Read")
        self.assertNotContains(r, "Paused")
        self.assertNotContains(r, "Theirs")
        self.assertContains(r, "1/1")
        self.assertEqual(r.context["best_streak"], 1)
        self.assertEqual(r.context["progress"]["xp_into"], 10)


class AdminDashboardHabitStatsTests(TestCase):
    def setUp(self):
        self.admin = make_user("boss@example.com", is_staff=True, display_name="Boss")
        self.user = make_user()

    def test_shows_habit_stats_and_clean_integrity(self):
        h = Habit.objects.create(user=self.user, title="Run", difficulty="HARD")
        Habit.objects.create(user=self.user, title="Paused", is_active=False)
        complete_habit(self.user, h.pk)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("admin_dashboard"))
        self.assertEqual((r.context["habit_total"], r.context["habit_active"], r.context["completions_24h"], r.context["total_xp_awarded"]),
                         (2, 1, 1, 30))
        self.assertContains(r, "total XP equals the sum of their completions")
        self.assertEqual(r.context["xp_mismatches"], 0)

    def test_integrity_check_flags_xp_that_does_not_match_completions(self):
        User.objects.filter(pk=self.user.pk).update(total_xp=50)  # XP with no completions behind it
        self.client.force_login(self.admin)
        r = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(r.context["xp_mismatches"], 1)
        self.assertContains(r, "1 user(s) have a total XP that does not match")

    def test_soft_deleted_habit_keeps_xp_consistent(self):
        from habits.services import soft_delete_habit

        h = Habit.objects.create(user=self.user, title="Run")
        complete_habit(self.user, h.pk)
        soft_delete_habit(h)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).context["xp_mismatches"], 0)

    def test_roles_cannot_open_each_others_pages(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("admin_dashboard")), reverse("dashboard"), target_status_code=302)
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("user_dashboard")), reverse("dashboard"), target_status_code=302)
        self.assertRedirects(self.client.get(reverse("habit_list")), reverse("dashboard"), target_status_code=302)

    def test_admin_can_view_but_not_edit_habits_in_django_admin(self):
        su = User.objects.create_superuser("root@example.com", PW, display_name="Root")
        h = Habit.objects.create(user=self.user, title="Run")
        complete_habit(self.user, h.pk)
        self.client.force_login(su)
        for name in ("admin:habits_habit_changelist", "admin:habits_habitcompletion_changelist", "admin:gamification_habitstreak_changelist"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertContains(self.client.get(reverse("admin:habits_habit_changelist")), "Run")
        self.assertEqual(self.client.get(reverse("admin:habits_habit_add")).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:habits_habit_delete", args=[h.pk]), {"post": "yes"}).status_code, 403)
        self.assertTrue(Habit.objects.filter(pk=h.pk).exists())
