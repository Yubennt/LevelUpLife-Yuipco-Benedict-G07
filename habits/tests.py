from datetime import time

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from .models import Habit, HabitTag, Tag

User = get_user_model()
PW = "Str0ng-pass-123"


def make_user(email="player@example.com", **kw):
    kw.setdefault("display_name", "Player One")
    return User.objects.create_user(email=email, password=PW, **kw)


def make_habit(user, title="Read", **kw):
    return Habit.objects.create(user=user, title=title, **kw)


class HabitModelTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_xp_reward_follows_difficulty_br16(self):
        for diff, xp in [("EASY", 10), ("MEDIUM", 20), ("HARD", 30)]:
            h = make_habit(self.user, f"h-{diff}", difficulty=diff)
            self.assertEqual(h.xp_reward, xp)
        h.difficulty = "EASY"
        h.save()
        self.assertEqual(Habit.objects.get(pk=h.pk).xp_reward, 10)

    def test_br09_title_unique_per_user_case_insensitive_in_database(self):
        make_habit(self.user, "Read")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_habit(self.user, "READ")
        make_habit(make_user("other@example.com"), "Read")  # another user may reuse it

    def test_br11_soft_deleted_habit_hidden_by_default_and_title_reusable(self):
        h = make_habit(self.user, "Read")
        h.deleted_at = timezone.now()
        h.is_active = False
        h.save()
        self.assertFalse(Habit.objects.filter(pk=h.pk).exists())
        self.assertTrue(Habit.all_objects.filter(pk=h.pk).exists())
        make_habit(self.user, "Read")

    def test_br13_reminder_only_on_active_habit_in_database(self):
        make_habit(self.user, "A", reminder_time=time(8, 0))
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_habit(self.user, "B", reminder_time=time(8, 0), is_active=False)

    def test_title_and_choice_checks_in_database(self):
        for bad in ({"title": ""}, {"title": "x", "frequency": "MONTHLY"}, {"title": "y", "difficulty": "INSANE"}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Habit.objects.create(user=self.user, **bad)


class TagModelTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_br10_tag_unique_per_user_case_insensitive(self):
        Tag.objects.create(user=self.user, name="Health")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(user=self.user, name="health")
        Tag.objects.create(user=make_user("o@example.com"), name="health")

    def test_empty_tag_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(user=self.user, name="")

    def test_many_to_many_and_no_duplicate_links(self):
        h = make_habit(self.user)
        t = Tag.objects.create(user=self.user, name="study")
        h.tags.add(t)
        self.assertEqual(list(h.tags.all()), [t])
        self.assertEqual(list(t.habits.all()), [h])
        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitTag.objects.create(habit=h, tag=t)


from django.urls import reverse  # noqa: E402

from .models import MAX_ACTIVE_HABITS  # noqa: E402


class HabitAccessTests(TestCase):
    def test_anonymous_redirected_to_login(self):
        for name in ("habit_list", "habit_create"):
            url = reverse(name)
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_admin_accounts_are_sent_to_their_own_dashboard(self):
        admin = make_user("boss@example.com", is_staff=True)
        self.client.force_login(admin)
        r = self.client.get(reverse("habit_list"), follow=True)
        self.assertRedirects(r, reverse("admin_dashboard"))
        self.assertContains(r, "have access")


class HabitCreateListTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)
        self.data = {"title": "Read 20 pages", "description": "Before bed", "frequency": "DAILY",
                     "difficulty": "MEDIUM", "reminder_time": "20:30", "tags": "Study, reading"}

    def test_create_saves_habit_linked_to_user_with_tags(self):
        r = self.client.post(reverse("habit_create"), self.data, follow=True)
        self.assertRedirects(r, reverse("habit_list"))
        self.assertContains(r, "created")
        h = Habit.objects.get(title="Read 20 pages")
        self.assertEqual((h.user, h.xp_reward, h.is_active, h.reminder_time), (self.user, 20, True, time(20, 30)))
        self.assertCountEqual(h.tags.values_list("name", flat=True), ["Study", "reading"])
        self.assertContains(r, "#Study")

    def test_reuses_existing_tag_case_insensitively(self):
        Tag.objects.create(user=self.user, name="Study")
        self.client.post(reverse("habit_create"), {**self.data, "tags": "study"})
        self.assertEqual(Tag.objects.filter(user=self.user).count(), 1)

    def test_validation_errors_br07_br09_br10(self):
        make_habit(self.user, "Read 20 pages")
        cases = [
            ({"title": ""}, "title"),
            ({"title": "x" * 101}, "title"),
            ({"title": "READ 20 PAGES"}, "title"),                       # BR-09 duplicate, any case
            ({"frequency": "MONTHLY"}, "frequency"),
            ({"difficulty": "INSANE"}, "difficulty"),
            ({"title": "Tags", "tags": "a,b,c,d,e,f"}, "tags"),         # BR-10 max 5
            ({"title": "Tags", "tags": "x" * 31}, "tags"),               # BR-10 max 30 chars
            ({"title": "Tags", "reminder_time": "25:99"}, "reminder_time"),
        ]
        for change, field in cases:
            r = self.client.post(reverse("habit_create"), {**self.data, **change})
            self.assertIn(field, r.context["form"].errors, change)
            self.assertContains(r, "Please fix the errors")
        self.assertEqual(Habit.objects.filter(user=self.user).count(), 1)

    def test_duplicate_tags_in_input_are_counted_once(self):
        self.client.post(reverse("habit_create"), {**self.data, "tags": "a, A, b,, "})
        self.assertEqual(Habit.objects.get(title="Read 20 pages").tags.count(), 2)

    def test_br08_cannot_exceed_20_active_habits(self):
        Habit.objects.bulk_create([Habit(user=self.user, title=f"H{i}") for i in range(MAX_ACTIVE_HABITS)])
        r = self.client.post(reverse("habit_create"), self.data)
        self.assertContains(r, "already have 20 active habits")
        self.assertFalse(Habit.objects.filter(title="Read 20 pages").exists())

    def test_inactive_habits_do_not_count_toward_the_limit(self):
        Habit.objects.bulk_create([Habit(user=self.user, title=f"H{i}", is_active=False) for i in range(MAX_ACTIVE_HABITS)])
        self.client.post(reverse("habit_create"), self.data)
        self.assertTrue(Habit.objects.filter(title="Read 20 pages").exists())

    def test_list_shows_only_own_habits(self):
        make_habit(self.user, "Mine")
        make_habit(make_user("o@example.com"), "Theirs")
        r = self.client.get(reverse("habit_list"))
        self.assertContains(r, "Mine")
        self.assertNotContains(r, "Theirs")

    def test_list_search_and_filters(self):
        a = make_habit(self.user, "Run", frequency="DAILY")
        b = make_habit(self.user, "Weekly review", frequency="WEEKLY", is_active=False)
        tag = Tag.objects.create(user=self.user, name="health")
        a.tags.add(tag)
        url = reverse("habit_list")
        def titles(**params):
            return [h.title for h in self.client.get(url, params).context["habits"]]
        self.assertEqual(titles(), ["Run", "Weekly review"])
        self.assertEqual(titles(q="weekly"), ["Weekly review"])
        self.assertEqual(titles(frequency="DAILY"), ["Run"])
        self.assertEqual(titles(status="inactive"), ["Weekly review"])
        self.assertEqual(titles(status="active"), ["Run"])
        self.assertEqual(titles(tag=tag.id), ["Run"])
        self.assertEqual(titles(tag="abc", frequency="bogus"), ["Run", "Weekly review"])  # bad values ignored
        self.assertContains(self.client.get(url, {"q": "zzz"}), "No habits match those filters")


class HabitDetailEditDeleteTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.other = make_user("o@example.com")
        self.client.force_login(self.user)
        self.habit = make_habit(self.user, "Run", difficulty="EASY")
        self.theirs = make_habit(self.other, "Theirs")

    def test_detail_shows_own_habit(self):
        r = self.client.get(reverse("habit_detail", args=[self.habit.pk]))
        self.assertContains(r, "Run")

    def test_br06_other_users_habits_are_404_for_every_action(self):
        for name in ("habit_detail", "habit_edit", "habit_delete", "habit_toggle"):
            url = reverse(name, args=[self.theirs.pk])
            self.assertEqual(self.client.get(url).status_code if name != "habit_toggle" else self.client.post(url).status_code, 404, name)
        self.assertEqual(self.client.post(reverse("habit_delete", args=[self.theirs.pk])).status_code, 404)
        self.theirs.refresh_from_db()
        self.assertIsNone(self.theirs.deleted_at)
        self.assertTrue(self.theirs.is_active)

    def test_edit_updates_habit_and_xp_follows_difficulty(self):
        r = self.client.post(reverse("habit_edit", args=[self.habit.pk]), {
            "title": "Run 5K", "description": "", "frequency": "WEEKLY", "difficulty": "HARD", "reminder_time": "", "tags": "fitness"},
            follow=True)
        self.assertRedirects(r, reverse("habit_detail", args=[self.habit.pk]))
        self.assertContains(r, "updated")
        self.habit.refresh_from_db()
        self.assertEqual((self.habit.title, self.habit.frequency, self.habit.xp_reward), ("Run 5K", "WEEKLY", 30))
        self.assertEqual(list(self.habit.tags.values_list("name", flat=True)), ["fitness"])

    def test_edit_keeps_own_title_but_blocks_another_habits_title(self):
        make_habit(self.user, "Meditate")
        base = {"description": "", "frequency": "DAILY", "difficulty": "EASY", "reminder_time": "", "tags": ""}
        ok = self.client.post(reverse("habit_edit", args=[self.habit.pk]), {**base, "title": "run"})
        self.assertEqual(ok.status_code, 302)  # only case changed on its own title
        bad = self.client.post(reverse("habit_edit", args=[self.habit.pk]), {**base, "title": "MEDITATE"})
        self.assertIn("title", bad.context["form"].errors)

    def test_edit_cannot_set_reminder_on_inactive_habit_br13(self):
        self.habit.is_active = False
        self.habit.save()
        r = self.client.post(reverse("habit_edit", args=[self.habit.pk]), {
            "title": "Run", "description": "", "frequency": "DAILY", "difficulty": "EASY", "reminder_time": "07:00", "tags": ""})
        self.assertIn("reminder_time", r.context["form"].errors)

    def test_delete_is_soft_br11(self):
        page = self.client.get(reverse("habit_delete", args=[self.habit.pk]))
        self.assertContains(page, "Delete")
        r = self.client.post(reverse("habit_delete", args=[self.habit.pk]), follow=True)
        self.assertRedirects(r, reverse("habit_list"))
        self.assertContains(r, "deleted")
        self.assertNotContains(r, ">Run<")
        row = Habit.all_objects.get(pk=self.habit.pk)  # row still exists
        self.assertIsNotNone(row.deleted_at)
        self.assertFalse(row.is_active)
        self.assertEqual(self.client.get(reverse("habit_detail", args=[self.habit.pk])).status_code, 404)

    def test_get_does_not_delete(self):
        self.client.get(reverse("habit_delete", args=[self.habit.pk]))
        self.assertIsNone(Habit.objects.get(pk=self.habit.pk).deleted_at)

    def test_toggle_deactivates_and_clears_reminder_then_reactivates(self):
        self.habit.reminder_time = time(7, 0)
        self.habit.save()
        url = reverse("habit_toggle", args=[self.habit.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        r = self.client.post(url, follow=True)
        self.assertContains(r, "now inactive")
        self.habit.refresh_from_db()
        self.assertFalse(self.habit.is_active)
        self.assertIsNone(self.habit.reminder_time)
        r = self.client.post(url, follow=True)
        self.assertContains(r, "active again")
        self.habit.refresh_from_db()
        self.assertTrue(self.habit.is_active)

    def test_br08_cannot_reactivate_when_20_are_active(self):
        self.habit.is_active = False
        self.habit.save()
        Habit.objects.bulk_create([Habit(user=self.user, title=f"H{i}") for i in range(MAX_ACTIVE_HABITS)])
        r = self.client.post(reverse("habit_toggle", args=[self.habit.pk]), follow=True)
        self.assertContains(r, "already have 20 active habits")
        self.habit.refresh_from_db()
        self.assertFalse(self.habit.is_active)


class CompletionStreakModelTests(TestCase):
    def setUp(self):
        from datetime import date

        self.user = make_user()
        self.habit = make_habit(self.user)
        self.day = date(2026, 11, 25)

    def test_br14_one_completion_per_habit_per_period_in_database(self):
        from .models import HabitCompletion

        HabitCompletion.objects.create(habit=self.habit, user=self.user, period_start=self.day, xp_earned=10)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitCompletion.objects.create(habit=self.habit, user=self.user, period_start=self.day, xp_earned=10)

    def test_xp_earned_must_be_10_20_or_30(self):
        from .models import HabitCompletion

        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitCompletion.objects.create(habit=self.habit, user=self.user, period_start=self.day, xp_earned=15)

    def test_br11_habit_with_history_cannot_be_hard_deleted(self):
        from django.db.models import ProtectedError

        from .models import HabitCompletion

        HabitCompletion.objects.create(habit=self.habit, user=self.user, period_start=self.day, xp_earned=10)
        with self.assertRaises(ProtectedError):
            Habit.all_objects.get(pk=self.habit.pk).delete()

    def test_br23_streak_checks_in_database(self):
        from gamification.models import HabitStreak

        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitStreak.objects.create(habit=self.habit, current_streak=3, longest_streak=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HabitStreak.objects.create(habit=self.habit, current_streak=-1, longest_streak=0)


class SeedDemoTests(TestCase):
    def test_seed_creates_consistent_data_and_is_repeatable(self):
        from io import StringIO

        from django.core.management import call_command

        from gamification.models import HabitStreak
        from .models import HabitCompletion

        call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", stdout=StringIO())  # second run changes nothing
        self.assertEqual(User.objects.count(), 3)
        admin = User.objects.get(email="admin@levelup.test")
        self.assertTrue(admin.is_staff and admin.is_superuser)
        demo = User.objects.get(email="demo@levelup.test")
        self.assertFalse(demo.is_staff)
        self.assertEqual(Habit.objects.filter(user=demo).count(), 5)
        self.assertEqual(Habit.objects.get(user=demo, title="Morning run").streak.current_streak, 4)
        for u in (demo, User.objects.get(email="friend@levelup.test")):  # XP always equals the sum of completions
            earned = sum(HabitCompletion.objects.filter(user=u).values_list("xp_earned", flat=True))
            self.assertEqual(u.total_xp, earned)
        self.assertTrue(HabitStreak.objects.filter(habit__title="Read 20 pages", current_streak=2).exists())
        for email, pw, target in [("demo@levelup.test", "Demo-pass-123", "user_dashboard"), ("admin@levelup.test", "Admin-pass-123", "admin_dashboard")]:
            self.client.logout()
            r = self.client.post(reverse("login"), {"username": email, "password": pw}, follow=True)
            self.assertRedirects(r, reverse(target))


class HabitHardeningTests(TestCase):
    """PD3 hardening tests: validation, access control, CSRF, error pages, atomicity, XSS, pagination."""

    def setUp(self):
        self.user = make_user("player@example.com")
        self.other = make_user("other@example.com")
        self.admin = make_user("admin@example.com", is_staff=True, display_name="Admin")
        self.habit = make_habit(self.user, "Morning walk", difficulty="MEDIUM")
        self.other_habit = make_habit(self.other, "Secret habit", difficulty="EASY")

    def test_valid_habit_create_and_edit_normalizes_whitespace(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("habit_create"), {
            "title": "  Drink water  ",
            "description": "   ",
            "frequency": "DAILY",
            "difficulty": "EASY",
            "reminder_time": "",
            "tags": "health, Hydration",
        }, follow=True)
        self.assertRedirects(r, reverse("habit_list"))
        created = Habit.objects.get(user=self.user, title="Drink water")
        self.assertIsNone(created.description)
        self.assertEqual(created.xp_reward, 10)

        r = self.client.post(reverse("habit_edit", args=[created.pk]), {
            "title": "Drink 2L water",
            "description": "  Stay hydrated  ",
            "frequency": "DAILY",
            "difficulty": "HARD",
            "reminder_time": "",
            "tags": "health",
        }, follow=True)
        self.assertRedirects(r, reverse("habit_detail", args=[created.pk]))
        created.refresh_from_db()
        self.assertEqual((created.title, created.description, created.xp_reward), ("Drink 2L water", "Stay hydrated", 30))

    def test_invalid_whitespace_and_oversized_ids_do_not_crash(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("habit_create"), {
            "title": "   ",
            "description": "",
            "frequency": "DAILY",
            "difficulty": "EASY",
            "tags": "",
        })
        self.assertIn("title", r.context["form"].errors)
        self.assertEqual(self.client.get("/habits/999999999999999999999999/").status_code, 404)
        self.assertEqual(self.client.get(reverse("habit_list"), {"tag": "999999999999999999999999"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("habit_detail", args=[self.habit.pk]), {"page": "not-a-number"}).status_code, 200)

    def test_all_core_habit_views_require_login(self):
        from gamification.services import complete_habit

        c = complete_habit(self.user, self.habit.pk).completion
        get_urls = [
            reverse("habit_list"),
            reverse("habit_create"),
            reverse("habit_detail", args=[self.habit.pk]),
            reverse("habit_edit", args=[self.habit.pk]),
            reverse("habit_delete", args=[self.habit.pk]),
        ]
        post_urls = [
            reverse("habit_toggle", args=[self.habit.pk]),
            reverse("habit_complete", args=[self.habit.pk]),
            reverse("completion_undo", args=[c.pk]),
        ]
        for url in get_urls:
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", msg_prefix=url)
        for url in post_urls:
            self.assertRedirects(self.client.post(url), f"{reverse('login')}?next={url}", msg_prefix=url)

    def test_admin_role_blocked_from_all_habit_actions(self):
        from gamification.services import complete_habit

        c = complete_habit(self.user, self.habit.pk).completion
        self.client.force_login(self.admin)
        for url in [
            reverse("habit_list"),
            reverse("habit_create"),
            reverse("habit_detail", args=[self.habit.pk]),
            reverse("habit_edit", args=[self.habit.pk]),
            reverse("habit_delete", args=[self.habit.pk]),
        ]:
            r = self.client.get(url, follow=True)
            self.assertRedirects(r, reverse("admin_dashboard"), msg_prefix=url)
            self.assertContains(r, "have access")
        for url in [
            reverse("habit_create"),
            reverse("habit_edit", args=[self.habit.pk]),
            reverse("habit_delete", args=[self.habit.pk]),
            reverse("habit_toggle", args=[self.habit.pk]),
            reverse("habit_complete", args=[self.habit.pk]),
            reverse("completion_undo", args=[c.pk]),
        ]:
            r = self.client.post(url, {"title": "Admin Hack"})
            self.assertRedirects(r, reverse("dashboard"), target_status_code=302, msg_prefix=url)
        self.assertFalse(Habit.objects.filter(user=self.admin).exists())

    def test_blocked_access_to_another_users_habit_and_tags(self):
        from gamification.services import complete_habit

        other_tag = Tag.objects.create(user=self.other, name="private")
        self.other_habit.tags.add(other_tag)
        other_completion = complete_habit(self.other, self.other_habit.pk).completion

        self.client.force_login(self.user)
        for name in ("habit_detail", "habit_edit", "habit_delete"):
            self.assertEqual(self.client.get(reverse(name, args=[self.other_habit.pk])).status_code, 404)
        for name in ("habit_edit", "habit_delete", "habit_toggle", "habit_complete"):
            self.assertEqual(self.client.post(reverse(name, args=[self.other_habit.pk])).status_code, 404)

        r = self.client.post(reverse("completion_undo", args=[other_completion.pk]), follow=True)
        self.assertContains(r, "could not be found")
        self.assertEqual(User.objects.get(pk=self.other.pk).total_xp, 10)

        r_tag = self.client.get(reverse("habit_list"), {"tag": other_tag.pk})
        self.assertEqual(list(r_tag.context["habits"]), [])

    def test_csrf_token_required_on_post_forms(self):
        from django.test import Client

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        for url in [
            reverse("habit_create"),
            reverse("habit_complete", args=[self.habit.pk]),
            reverse("habit_toggle", args=[self.habit.pk]),
            reverse("habit_delete", args=[self.habit.pk]),
        ]:
            self.assertEqual(csrf_client.post(url, {"title": "No CSRF"}).status_code, 403, url)

    def test_state_changing_endpoints_require_post_and_delete_confirms(self):
        from gamification.services import complete_habit

        c = complete_habit(self.user, self.habit.pk).completion
        self.client.force_login(self.user)
        for url in [
            reverse("habit_toggle", args=[self.habit.pk]),
            reverse("habit_complete", args=[self.habit.pk]),
            reverse("completion_undo", args=[c.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 405, url)

        confirm = self.client.get(reverse("habit_delete", args=[self.habit.pk]))
        self.assertEqual(confirm.status_code, 200)
        self.assertContains(confirm, "Yes, delete this habit")
        self.assertTrue(Habit.objects.filter(pk=self.habit.pk).exists())

    def test_custom_404_and_500_pages_when_debug_false(self):
        from django.test import RequestFactory, override_settings
        from django.views.defaults import server_error

        self.client.force_login(self.user)
        with override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1"]):
            r_missing = self.client.get("/nonexistent-quest-page/")
            self.assertEqual(r_missing.status_code, 404)
            self.assertContains(r_missing, "Quest not found", status_code=404)
            self.assertNotContains(r_missing, "Traceback", status_code=404)

            r_other = self.client.get(reverse("habit_detail", args=[self.other_habit.pk]))
            self.assertEqual(r_other.status_code, 404)
            self.assertContains(r_other, "Quest not found", status_code=404)

            r_500 = server_error(RequestFactory().get("/"))
            self.assertEqual(r_500.status_code, 500)
            self.assertIn(b"Something went wrong", r_500.content)
            self.assertNotIn(b"Traceback", r_500.content)

    def test_xss_payload_in_habit_fields_is_escaped(self):
        payload = "<script>alert('xss')</script>"
        self.client.force_login(self.user)
        self.client.post(reverse("habit_create"), {
            "title": payload,
            "description": payload,
            "frequency": "DAILY",
            "difficulty": "EASY",
            "tags": payload[:30],
        })
        created = Habit.objects.get(user=self.user, title=payload)
        self.client.post(reverse("habit_complete", args=[created.pk]), {"note": payload})

        for r in (
            self.client.get(reverse("habit_list")),
            self.client.get(reverse("habit_detail", args=[created.pk])),
            self.client.get(reverse("user_dashboard")),
        ):
            self.assertNotContains(r, payload)
            self.assertContains(r, "&lt;script&gt;")

    def test_multi_step_habit_save_and_deactivate_are_atomic(self):
        from unittest.mock import patch

        from gamification.models import HabitStreak
        from habits.forms import HabitForm
        from habits.services import deactivate_habit

        form = HabitForm(
            data={"title": "Atomic Habit", "description": "", "frequency": "DAILY", "difficulty": "EASY", "tags": "atomic"},
            user=self.user,
        )
        self.assertTrue(form.is_valid())
        with patch("habits.forms.Tag.objects.create", side_effect=RuntimeError("db failure")):
            with self.assertRaises(RuntimeError):
                form.save()
        self.assertFalse(Habit.objects.filter(user=self.user, title="Atomic Habit").exists())

        HabitStreak.objects.create(habit=self.habit, current_streak=3, longest_streak=3)
        with patch.object(Habit, "save", side_effect=RuntimeError("db failure")):
            with self.assertRaises(RuntimeError):
                deactivate_habit(self.habit)
        self.habit.refresh_from_db()
        self.assertTrue(self.habit.is_active)
        self.assertEqual(HabitStreak.objects.get(habit=self.habit).current_streak, 3)

    def test_habit_detail_paginates_completions_beyond_30(self):
        from datetime import date, timedelta

        from .models import HabitCompletion

        base_day = date(2026, 1, 1)
        HabitCompletion.objects.bulk_create([
            HabitCompletion(habit=self.habit, user=self.user, period_start=base_day + timedelta(days=i), xp_earned=20)
            for i in range(35)
        ])
        self.client.force_login(self.user)
        p1 = self.client.get(reverse("habit_detail", args=[self.habit.pk]))
        p2 = self.client.get(reverse("habit_detail", args=[self.habit.pk]), {"page": 2})
        self.assertEqual(len(p1.context["history"]), 30)
        self.assertEqual(len(p2.context["history"]), 5)
        self.assertEqual(p1.context["completion_count"], 35)
        self.assertContains(p1, "Page 1 of 2")

    def test_list_and_dashboard_queries_stay_bounded_with_more_habits(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.client.force_login(self.user)
        t1 = Tag.objects.create(user=self.user, name="t1")
        self.habit.tags.add(t1)
        with CaptureQueriesContext(connection) as q_small_list:
            self.client.get(reverse("habit_list"))
        with CaptureQueriesContext(connection) as q_small_dash:
            self.client.get(reverse("user_dashboard"))

        for i in range(8):
            h = make_habit(self.user, f"Extra {i}")
            tag = Tag.objects.create(user=self.user, name=f"tag{i}")
            h.tags.add(tag)

        with CaptureQueriesContext(connection) as q_large_list:
            self.client.get(reverse("habit_list"))
        with CaptureQueriesContext(connection) as q_large_dash:
            self.client.get(reverse("user_dashboard"))

        self.assertEqual(len(q_small_list), len(q_large_list))
        self.assertEqual(len(q_small_dash), len(q_large_dash))
