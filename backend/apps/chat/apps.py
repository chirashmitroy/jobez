from django.apps import AppConfig


class ChatConfig(AppConfig):
    name = "apps.chat"

    def ready(self):
        from apps.chat import receivers
        from apps.core.signals import content_moderated, profile_banned

        profile_banned.connect(receivers.on_profile_banned, dispatch_uid="chat_ban")
        content_moderated.connect(receivers.on_content_moderated, dispatch_uid="chat_moderation")
