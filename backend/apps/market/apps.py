from django.apps import AppConfig


class MarketConfig(AppConfig):
    name = "apps.market"

    def ready(self):
        from apps.core.signals import content_moderated, profile_banned
        from apps.market import receivers

        profile_banned.connect(receivers.on_profile_banned, dispatch_uid="market_ban")
        content_moderated.connect(receivers.on_content_moderated, dispatch_uid="market_moderation")
