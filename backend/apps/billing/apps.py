from django.apps import AppConfig


class BillingConfig(AppConfig):
    name = "apps.billing"

    def ready(self):
        from apps.billing import receivers
        from apps.core.signals import profile_banned

        profile_banned.connect(receivers.on_profile_banned, dispatch_uid="billing_ban")
