from django.apps import AppConfig


class PrivacyConfig(AppConfig):
    name = "apps.privacy"

    def ready(self):
        from apps.core.signals import case_closed, case_opened, case_parties_added
        from apps.privacy import receivers

        case_opened.connect(receivers.on_case_opened, dispatch_uid="privacy_case_opened")
        case_parties_added.connect(receivers.on_case_parties_added, dispatch_uid="privacy_case_parties")
        case_closed.connect(receivers.on_case_closed, dispatch_uid="privacy_case_closed")
