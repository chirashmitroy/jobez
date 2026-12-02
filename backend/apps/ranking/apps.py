from django.apps import AppConfig


class RankingConfigApp(AppConfig):
    name = "apps.ranking"
    label = "ranking"

    def ready(self):
        from apps.core import signals
        from apps.ranking import receivers

        signals.application_submitted.connect(
            receivers.on_application_submitted, dispatch_uid="ranking_submitted"
        )
        signals.application_status_changed.connect(
            receivers.on_application_status_changed, dispatch_uid="ranking_status"
        )
        for signal in (
            signals.review_created,
            signals.profile_standing_changed,
            signals.credential_verified,
            signals.skill_assessed,
            signals.profile_ranking_inputs_changed,
        ):
            signal.connect(receivers.on_profile_inputs_changed, dispatch_uid=f"ranking_inputs_{id(signal)}")
        signals.project_completed.connect(receivers.on_project_completed, dispatch_uid="ranking_completed")
        signals.profile_banned.connect(receivers.on_profile_banned, dispatch_uid="ranking_banned")
        signals.content_moderated.connect(receivers.on_content_moderated, dispatch_uid="ranking_moderated")
        signals.flag_confirmed.connect(receivers.on_flag_confirmed, dispatch_uid="ranking_flag_confirmed")
