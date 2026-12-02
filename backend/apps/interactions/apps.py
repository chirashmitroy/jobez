from django.apps import AppConfig


class InteractionsConfig(AppConfig):
    name = "apps.interactions"

    def ready(self):
        from apps.core.signals import content_moderated, profile_banned
        from apps.interactions import receivers

        profile_banned.connect(receivers.on_profile_banned, dispatch_uid="interactions_ban")
        content_moderated.connect(receivers.on_content_moderated, dispatch_uid="interactions_moderation")
