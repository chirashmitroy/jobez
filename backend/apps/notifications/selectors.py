from apps.notifications.models import Notification
from apps.users.models import Profile


def notifications_for(recipient: Profile, is_read: str | None, category: str | None):
    notifications = Notification.objects.filter(recipient=recipient)
    if is_read in ("true", "false"):
        notifications = notifications.filter(is_read=is_read == "true")
    if category:
        notifications = notifications.filter(category=category[:20])
    return notifications
