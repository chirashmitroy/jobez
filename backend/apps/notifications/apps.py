from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    name = "apps.notifications"

    def ready(self):
        from apps.core.signals import phone_otp_requested
        from apps.notifications import receivers

        phone_otp_requested.connect(receivers.on_phone_otp_requested, dispatch_uid="notifications_otp")
