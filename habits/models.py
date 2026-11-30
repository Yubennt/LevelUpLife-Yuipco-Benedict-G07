"""Habit tables from the SDD data dictionary (tags, habits, habit_tags)."""
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Length, Lower
from django.db.models.lookups import GreaterThanOrEqual
from django.utils import timezone

MAX_ACTIVE_HABITS = 20   # BR-08
MAX_TAGS_PER_HABIT = 5   # BR-10
XP_BY_DIFFICULTY = {"EASY": 10, "MEDIUM": 20, "HARD": 30}  # BR-16


class Frequency(models.TextChoices):
    DAILY = "DAILY", "Daily"
    WEEKLY = "WEEKLY", "Weekly"


class Difficulty(models.TextChoices):
    EASY = "EASY", "Easy"
    MEDIUM = "MEDIUM", "Medium"
    HARD = "HARD", "Hard"


class Tag(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tags")
    name = models.CharField(max_length=30)

    class Meta:
        db_table = "tags"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=GreaterThanOrEqual(Length("name"), 1), name="tags_name_not_empty"),
            # BR-10: tag names are unique per user, ignoring case
            models.UniqueConstraint(F("user"), Lower("name"), name="tags_user_name_ci_unique"),
        ]

    def __str__(self):
        return self.name


class ActiveHabitManager(models.Manager):
    """The default manager hides soft-deleted habits (BR-11)."""

    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class Habit(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="habits")
    title = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    frequency = models.CharField(max_length=10, choices=Frequency.choices, default=Frequency.DAILY)
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices, default=Difficulty.EASY)
    xp_reward = models.SmallIntegerField(default=10, editable=False)
    start_date = models.DateField(default=timezone.localdate)
    reminder_time = models.TimeField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(blank=True, null=True)
    tags = models.ManyToManyField(Tag, through="HabitTag", related_name="habits", blank=True)

    objects = ActiveHabitManager()   # default: excludes soft-deleted rows
    all_objects = models.Manager()   # includes soft-deleted rows (admin, history)

    class Meta:
        db_table = "habits"
        ordering = ["title"]
        constraints = [
            models.CheckConstraint(condition=GreaterThanOrEqual(Length("title"), 1), name="habits_title_not_empty"),
            models.CheckConstraint(condition=Q(frequency__in=["DAILY", "WEEKLY"]), name="habits_frequency_valid"),
            models.CheckConstraint(condition=Q(difficulty__in=["EASY", "MEDIUM", "HARD"]), name="habits_difficulty_valid"),
            models.CheckConstraint(
                condition=(Q(difficulty="EASY", xp_reward=10) | Q(difficulty="MEDIUM", xp_reward=20) | Q(difficulty="HARD", xp_reward=30)),
                name="habits_xp_matches_difficulty",
            ),
            # BR-13: a reminder time is only allowed on an active habit
            models.CheckConstraint(condition=Q(reminder_time__isnull=True) | Q(is_active=True), name="habits_reminder_only_if_active"),
            # BR-09: no two non-deleted habits with the same title per user (case-insensitive)
            models.UniqueConstraint(F("user"), Lower("title"), condition=Q(deleted_at__isnull=True), name="habits_user_title_ci_unique_active"),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # BR-16: XP per completion is fixed by difficulty
        self.xp_reward = XP_BY_DIFFICULTY.get(self.difficulty, self.xp_reward)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "difficulty" in update_fields:
            kwargs["update_fields"] = {*update_fields, "xp_reward"}
        super().save(*args, **kwargs)

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    @property
    def period_label(self):
        return "week" if self.frequency == Frequency.WEEKLY else "day"


class HabitTag(models.Model):
    habit = models.ForeignKey(Habit, on_delete=models.CASCADE, related_name="habit_tags")
    tag = models.ForeignKey(Tag, on_delete=models.CASCADE, related_name="habit_tags")

    class Meta:
        db_table = "habit_tags"
        constraints = [models.UniqueConstraint(fields=["habit", "tag"], name="habit_tags_habit_tag_unique")]

    def __str__(self):
        return f"{self.habit_id}:{self.tag_id}"


class HabitCompletion(models.Model):
    """One completion of a habit for one period (SDD `habit_completions`)."""

    # PROTECT: a habit with history can never be hard-deleted (BR-11)
    habit = models.ForeignKey(Habit, on_delete=models.PROTECT, related_name="completions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="completions")
    period_start = models.DateField()  # the day (DAILY) or the Monday of the week (WEEKLY), in the user's time zone
    completed_at = models.DateTimeField(default=timezone.now)
    xp_earned = models.SmallIntegerField()  # snapshot of the XP awarded (BR-16)
    note = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        db_table = "habit_completions"
        ordering = ["-period_start"]
        indexes = [models.Index(fields=["user", "period_start"], name="completions_user_period_idx")]
        constraints = [
            # BR-14: at most one completion per habit per period
            models.UniqueConstraint(fields=["habit", "period_start"], name="completions_habit_period_unique"),
            models.CheckConstraint(condition=Q(xp_earned__in=[10, 20, 30]), name="completions_xp_valid"),
        ]

    def __str__(self):
        return f"{self.habit_id} @ {self.period_start}"
