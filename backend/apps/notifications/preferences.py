from apps.notifications.models import Category, Channel, NotificationPreference

CHANNEL_FIELDS = {Channel.REALTIME: "realtime", Channel.SMS: "sms"}


def preference_for(profile, category: str) -> NotificationPreference | None:
    return NotificationPreference.objects.filter(profile=profile, category=category).first()


def channel_allowed(profile, template, channel: str) -> bool:
    if template.is_mandatory or channel not in CHANNEL_FIELDS:
        return True
    preference = preference_for(profile, template.category)
    return preference is None or getattr(preference, CHANNEL_FIELDS[channel])


def preferences_of(profile) -> list:
    saved = {item.category: item for item in NotificationPreference.objects.filter(profile=profile)}
    rows = []
    for category in Category:
        item = saved.get(category) or NotificationPreference(profile=profile, category=category)
        rows.append(item)
    return rows
