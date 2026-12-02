from django.apps import AppConfig


class WorkezBridgeConfig(AppConfig):
    name = "apps.workez_bridge"
    label = "workez_bridge"

    def ready(self):
        from apps.core import signals
        from apps.workez_bridge import receivers

        signals.subscription_changed.connect(
            receivers.on_subscription_changed, dispatch_uid="workez_subscription_changed"
        )
        signals.purchase_paid.connect(receivers.on_purchase_paid, dispatch_uid="workez_purchase_paid")
        signals.application_status_changed.connect(
            receivers.on_application_status_changed, dispatch_uid="workez_application_accepted"
        )
