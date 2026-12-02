from django.conf import settings
from django.db import models


class Level(models.Model):
    """Level thresholds (SDD 4.3). BR-19: xp_required = 50 * n * (n - 1). Seeded by a data migration."""

    level_number = models.IntegerField(primary_key=True)
    xp_required = models.IntegerField(unique=True)
    title = models.CharField(max_length=50)

    class Meta:
        db_table = "levels"
        ordering = ["level_number"]
        constraints = [
            models.CheckConstraint(condition=models.Q(level_number__gte=1), name="levels_level_number_gte_1"),
            models.CheckConstraint(condition=models.Q(xp_required__gte=0), name="levels_xp_required_gte_0"),
        ]

    def __str__(self):
        return f"Level {self.level_number}: {self.title}"

    @classmethod
    def for_xp(cls, total_xp):
        """BR-19: the highest level whose required XP is <= total XP."""
        return cls.objects.filter(xp_required__lte=total_xp).order_by("-level_number").first()


class HabitStreak(models.Model):
    """One streak record per habit (SDD `habit_streaks`, 1:1 with habits). BR-21 to BR-23."""

    habit = models.OneToOneField("habits.Habit", primary_key=True, on_delete=models.CASCADE, related_name="streak")
    current_streak = models.IntegerField(default=0)
    longest_streak = models.IntegerField(default=0)
    last_completed_period = models.DateField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "habit_streaks"
        constraints = [
            models.CheckConstraint(condition=models.Q(current_streak__gte=0), name="streaks_current_gte_0"),
            models.CheckConstraint(condition=models.Q(longest_streak__gte=models.F("current_streak")), name="streaks_longest_gte_current"),
        ]

    def __str__(self):
        return f"habit {self.habit_id}: {self.current_streak} (best {self.longest_streak})"


class LevelUpNotification(models.Model):
    """ISS-01: a persistent record of every level a player reached (one per user and level)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="level_notifications")
    # PROTECT: level definitions are seed data and must never disappear under a notification
    level = models.ForeignKey(Level, on_delete=models.PROTECT, related_name="notifications")
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "level_up_notifications"
        ordering = ["-created_at", "-level_id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "level"], name="notifications_user_level_unique"),
        ]

    def __str__(self):
        return f"{self.user_id}: reached level {self.level_id}"

    @property
    def is_read(self):
        return self.read_at is not None
