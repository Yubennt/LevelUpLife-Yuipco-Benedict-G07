"""Create the demo/test accounts and sample habits used for testing and the completion report.

    python manage.py seed_demo

Safe to run more than once: accounts that already exist are left alone.
"""
import zoneinfo
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from gamification.services import complete_habit
from habits.models import Habit, Tag

User = get_user_model()

ACCOUNTS = [
    ("admin@levelup.test", "Admin-pass-123", "Admin Ada"),
    ("demo@levelup.test", "Demo-pass-123", "Demo Player"),
    ("friend@levelup.test", "Friend-pass-123", "Friend Player"),
]


class Command(BaseCommand):
    help = "Create test accounts (admin + two players) with sample habits, completions, streaks and XP."

    @transaction.atomic
    def handle(self, *args, **options):
        if not User.objects.filter(email="admin@levelup.test").exists():
            User.objects.create_superuser("admin@levelup.test", "Admin-pass-123", display_name="Admin Ada")
            self.stdout.write("Created admin@levelup.test")

        demo = self._player("demo@levelup.test", "Demo-pass-123", "Demo Player", goal="Run a 10K by March", tz="Asia/Manila")
        if demo:
            run = self._habit(demo, "Morning run", "MEDIUM", "DAILY", ["health", "fitness"], "Easy 5 km around the park.", since=4)
            read = self._habit(demo, "Read 20 pages", "EASY", "DAILY", ["study"], since=1)
            review = self._habit(demo, "Weekly review", "HARD", "WEEKLY", ["planning"], since=7)
            self._habit(demo, "Meditate", "EASY", "DAILY", ["health"])
            self._habit(demo, "Learn guitar", "MEDIUM", "DAILY", ["music"], active=False)
            for back in (4, 3, 2, 1):  # a four-day run that can still be extended today
                self._complete(demo, run, back)
            for back in (1, 0):
                self._complete(demo, read, back)
            self._complete(demo, review, 7)

        friend = self._player("friend@levelup.test", "Friend-pass-123", "Friend Player", goal="Sleep earlier", tz="UTC")
        if friend:
            self._habit(friend, "Lights out by 10 pm", "HARD", "DAILY", ["sleep"])

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        for email, password, name in ACCOUNTS:
            self.stdout.write(f"  {email}  /  {password}  ({name})")

    def _player(self, email, password, name, goal, tz):
        if User.objects.filter(email=email).exists():
            self.stdout.write(f"{email} already exists, skipped")
            return None
        self.stdout.write(f"Created {email}")
        return User.objects.create_user(email, password, display_name=name, personal_goal=goal, time_zone=tz)

    def _habit(self, user, title, difficulty, frequency, tags, description="", active=True, since=0):
        """`since` = how many days ago the habit was started, so the start date matches its history."""
        zone = zoneinfo.ZoneInfo(user.time_zone)
        start = timezone.now().astimezone(zone).date() - timedelta(days=since)
        habit = Habit.objects.create(user=user, title=title, difficulty=difficulty, frequency=frequency,
                                     description=description or None, is_active=active, start_date=start)
        habit.tags.set([Tag.objects.get_or_create(user=user, name=t)[0] for t in tags])
        return habit

    def _complete(self, user, habit, days_back):
        """Log a completion `days_back` days ago through the real service, so XP, level and streak stay consistent."""
        zone = zoneinfo.ZoneInfo(user.time_zone)
        today = timezone.now().astimezone(zone).date()
        moment = datetime.combine(today - timedelta(days=days_back), time(9, 0), tzinfo=zone)
        if days_back == 0:
            moment = min(moment, timezone.now())
        complete_habit(user, habit.pk, now=moment)
