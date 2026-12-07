from django.utils.functional import SimpleLazyObject

from gamification.models import LevelUpNotification


def level_notifications(request):
    """Data for the small bell in the top bar: a player's own level-up notifications (BR-06, BR-20).

    The queries are lazy: they only run on pages that actually render the bell.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or user.is_staff:
        return {}
    mine = LevelUpNotification.objects.filter(user=user)
    return {
        "notif_unread": SimpleLazyObject(lambda: mine.filter(read_at__isnull=True).count()),
        "notif_recent": SimpleLazyObject(lambda: list(mine.select_related("level")[:6])),
    }
