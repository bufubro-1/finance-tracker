"""Lazy owner navigation context; never queries on anonymous, staff or Admin pages."""

from django.utils.functional import SimpleLazyObject

from .services import UpdateError, unread_notification_count


def notifications(request):
    def _count():
        user = getattr(request, "user", None)
        if (not user or not user.is_authenticated or not user.pk or not user.is_active
                or user.is_staff or user.is_superuser):
            return 0
        try:
            return unread_notification_count(user)
        except UpdateError as error:
            if error.code == "busy":
                return 0
            raise

    return {"unread_notification_count": SimpleLazyObject(_count)}
