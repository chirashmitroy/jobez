from django.apps import AppConfig


class VerificationConfig(AppConfig):
    name = "apps.verification"

    def ready(self):
        from apps.core.signals import purchase_paid
        from apps.verification import receivers

        purchase_paid.connect(receivers.on_purchase_paid, dispatch_uid="verification_purchase_paid")
