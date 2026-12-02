from django.db import transaction

from apps.billing.tasks import cancel_banned_subscriptions


def on_profile_banned(sender, profile, **kwargs):
    transaction.on_commit(lambda: cancel_banned_subscriptions.delay(profile.pk))
