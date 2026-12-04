from django.contrib import admin

from .models import Habit, Tag


class ReadOnlyAdmin(admin.ModelAdmin):
    """Admins may view every user's records but never change them (the owner does that in the app)."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Habit)
class HabitAdmin(ReadOnlyAdmin):
    list_display = ("title", "user", "frequency", "difficulty", "xp_reward", "is_active", "deleted_at")
    list_filter = ("frequency", "difficulty", "is_active")
    search_fields = ("title", "user__email", "user__display_name")

    def get_queryset(self, request):
        return Habit.all_objects.select_related("user")  # include soft-deleted habits for auditing


@admin.register(Tag)
class TagAdmin(ReadOnlyAdmin):
    list_display = ("name", "user")
    list_select_related = ("user",)
    search_fields = ("name", "user__email")


from .models import HabitCompletion  # noqa: E402


@admin.register(HabitCompletion)
class HabitCompletionAdmin(ReadOnlyAdmin):
    list_display = ("habit", "user", "period_start", "xp_earned", "completed_at")
    list_filter = ("period_start",)
    search_fields = ("habit__title", "user__email")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("habit", "user")
