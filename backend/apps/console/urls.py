from django.urls import path

from apps.console.views import billing, cases, dashboard, notifications, privacy, profiles, queues, system


def console_urls(site) -> list:
    def page(route, view, name, **options):
        return path(
            f"console/{route}",
            site.admin_view(view.as_view(admin_site=site, **options)),
            name=f"console_{name}",
        )

    return [
        page("", dashboard.DashboardView, "dashboard"),
        page("profiles/", profiles.ProfileSearchView, "profiles"),
        page("profiles/<int:pk>/", profiles.Profile360View, "profile_360"),
        page("profiles/<int:pk>/summary/", profiles.ProfileSummaryView, "profile_summary"),
        page("profiles/<int:pk>/restrict/", profiles.ProfileActionView, "restrict", action="restrict"),
        page("profiles/<int:pk>/ban/", profiles.ProfileActionView, "ban", action="ban"),
        page("profiles/<int:pk>/lift/", profiles.ProfileActionView, "lift", action="lift"),
        page("profiles/<int:pk>/hold/", profiles.ProfileActionView, "hold", action="hold"),
        page("profiles/<int:pk>/extend-plan/", profiles.ExtendPlanView, "extend_plan"),
        page("moderation/", queues.ModerationQueueView, "moderation"),
        page("moderation/<str:kind>/<int:pk>/", queues.ModerateView, "moderate"),
        page("moderation/report/<int:pk>/escalate/", queues.EscalateView, "escalate"),
        page("verification/", queues.VerificationQueueView, "verification"),
        page("cases/", cases.CaseListView, "cases"),
        page("cases/<int:pk>/", cases.CaseDetailView, "case"),
        page("cases/<int:pk>/evidence/<int:evidence_id>/", cases.EvidenceDownloadView, "case_evidence"),
        page("cases/<int:pk>/pack/", cases.PackDownloadView, "case_pack"),
        *[
            page(f"cases/<int:pk>/{action}/", cases.CaseActionView, f"case_{action}", action=action)
            for action in cases.CaseActionView.forms_by_action
        ],
        page("billing/<str:section>/", billing.BillingView, "billing"),
        page("billing/refunds/<int:pk>/approve/", billing.ApproveRefundView, "approve_refund"),
        page("notifications/", notifications.DeliveryLogView, "notifications"),
        page("notifications/templates/", notifications.TemplateListView, "templates"),
        page("notifications/broadcasts/", notifications.BroadcastListView, "broadcasts"),
        page(
            "notifications/broadcasts/<int:pk>/approve/",
            notifications.ApproveBroadcastView,
            "approve_broadcast",
        ),
        page("privacy/<str:section>/", privacy.PrivacyView, "privacy"),
        page("privacy/requests/<int:pk>/resolve/", privacy.ResolveRequestView, "resolve_request"),
        page("privacy/holds/<int:pk>/release/", privacy.ReleaseHoldView, "release_hold"),
        page("config/", system.ConfigView, "config"),
        page("audit/", system.AuditView, "audit"),
    ]
