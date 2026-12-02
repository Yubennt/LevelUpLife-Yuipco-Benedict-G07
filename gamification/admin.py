from django.contrib import admin

from habits.admin import ReadOnlyAdmin

from .models import HabitStreak, Level, LevelUpNotification


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    """Level thresholds are data-driven but fixed by BR-19, so they are view-only here."""

    list_display = ("level_number", "title", "xp_required")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HabitStreak)
class HabitStreakAdmin(ReadOnlyAdmin):
    list_display = ("habit", "current_streak", "longest_streak", "last_completed_period")
    list_select_related = ("habit",)


@admin.register(LevelUpNotification)
class LevelUpNotificationAdmin(ReadOnlyAdmin):
    list_display = ("user", "level", "created_at", "read_at")
    list_select_related = ("user", "level")
