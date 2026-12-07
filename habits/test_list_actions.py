"""My habits page: every habit row has its own Complete / Undo button, like the dashboard."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from habits.models import Habit, HabitCompletion

User = get_user_model()
PW = "Str0ng-pass-123"


def make_user(email):
    return User.objects.create_user(email=email, password=PW, display_name="Player")


class ListActionTests(TestCase):
    def setUp(self):
        self.user = make_user("p@example.com")
        self.other = make_user("o@example.com")
        self.easy = Habit.objects.create(user=self.user, title="Read", difficulty="EASY")
        self.hard = Habit.objects.create(user=self.user, title="Review", difficulty="HARD", frequency="WEEKLY")
        self.old = Habit.objects.create(user=self.user, title="Old habit", difficulty="MEDIUM", is_active=False)
        self.theirs = Habit.objects.create(user=self.other, title="Not mine", difficulty="EASY")
        self.client.force_login(self.user)
        self.list_url = reverse("habit_list")

    def complete(self, habit, next_url=None):
        return self.client.post(reverse("habit_complete", args=[habit.pk]), {"next": next_url or self.list_url})

    def test_every_active_habit_row_shows_a_complete_button_without_opening_it(self):
        r = self.client.get(self.list_url)
        self.assertContains(r, reverse("habit_complete", args=[self.easy.pk]))
        self.assertContains(r, reverse("habit_complete", args=[self.hard.pk]))
        self.assertContains(r, "Complete +10 XP")
        self.assertContains(r, "Complete +30 XP")

    def test_inactive_habit_is_listed_but_has_no_complete_button(self):
        r = self.client.get(self.list_url)
        self.assertContains(r, "Old habit")
        self.assertContains(r, "Inactive")
        self.assertNotContains(r, reverse("habit_complete", args=[self.old.pk]))

    def test_title_still_links_to_the_habit_page(self):
        self.assertContains(self.client.get(self.list_url), reverse("habit_detail", args=[self.easy.pk]))

    def test_complete_from_the_list_awards_xp_and_returns_to_the_list(self):
        r = self.complete(self.easy)
        self.assertRedirects(r, self.list_url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.total_xp, 10)
        page = self.client.get(self.list_url)
        self.assertContains(page, "Done this day")
        self.assertContains(page, "Undo")
        self.assertNotContains(page, "Complete +10 XP")

    def test_undo_from_the_list_takes_the_xp_back_and_returns_to_the_list(self):
        self.complete(self.easy)
        completion = HabitCompletion.objects.get(habit=self.easy)
        r = self.client.post(reverse("completion_undo", args=[completion.pk]), {"next": self.list_url})
        self.assertRedirects(r, self.list_url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.total_xp, 0)
        self.assertContains(self.client.get(self.list_url), "Complete +10 XP")

    def test_filters_are_kept_after_completing_from_a_filtered_list(self):
        url = self.list_url + "?status=active&q=Read"
        page = self.client.get(url)
        self.assertContains(page, 'value="/habits/?status=active&amp;q=Read"')
        self.assertRedirects(self.complete(self.easy, url), url)

    def test_redirect_target_outside_the_site_is_ignored(self):
        r = self.complete(self.easy, "https://evil.example/steal")
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil.example", r["Location"])

    def test_another_players_habit_is_not_listed_and_cannot_be_completed(self):
        self.assertNotContains(self.client.get(self.list_url), "Not mine")
        self.assertEqual(self.complete(self.theirs).status_code, 404)
        self.other.refresh_from_db()
        self.assertEqual(self.other.total_xp, 0)

    def test_complete_button_is_post_only_and_needs_login(self):
        self.assertEqual(self.client.get(reverse("habit_complete", args=[self.easy.pk])).status_code, 405)
        self.client.logout()
        r = self.client.post(reverse("habit_complete", args=[self.easy.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])

    def test_list_forms_carry_a_csrf_token(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        r = client.post(reverse("habit_complete", args=[self.easy.pk]), {"next": self.list_url})
        self.assertEqual(r.status_code, 403)   # without the token nothing happens
        self.assertContains(client.get(self.list_url), "csrfmiddlewaretoken")
