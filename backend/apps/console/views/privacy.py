from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.console import forms
from apps.console.views.base import ROW_LIMIT, ActionView, TableView, cell_link
from apps.privacy.models import Breach, DataRequest, LegalHold, PersonalDataAccess, RetentionRun
from apps.privacy.selectors import access_without_case_report
from apps.privacy.services.holds import release_hold
from apps.privacy.services.requests import resolve_request


def request_cells(item):
    resolve = reverse("admin:console_resolve_request", args=[item.pk])
    return [
        cell_link(f"{item.kind} #{item.pk}", resolve),
        item.profile,
        item.status,
        item.due_at,
        item.details[:80],
    ]


def hold_cells(item):
    release = (
        cell_link("Release", reverse("admin:console_release_hold", args=[item.pk]))
        if not item.released_at
        else ""
    )
    return [item.profile, item.case.number if item.case else "", item.reason, item.release_after, release]


SECTIONS = {
    "requests": (
        ["Request", "Profile", "Status", "Due", "Details"],
        lambda: DataRequest.objects.select_related("profile").order_by("due_at"),
        request_cells,
    ),
    "holds": (
        ["Profile", "Case", "Reason", "Release after", "Action"],
        lambda: LegalHold.objects.select_related("profile", "case").filter(released_at__isnull=True),
        hold_cells,
    ),
    "retention": (
        ["Rule", "Started", "Affected", "Dry run", "Duration ms"],
        lambda: RetentionRun.objects.select_related("rule").order_by("-started_at"),
        lambda item: [item.rule.key, item.started_at, item.affected, item.dry_run, item.duration_ms],
    ),
    "breaches": (
        ["Detected", "Severity", "Status", "Affected", "Users notified"],
        lambda: Breach.objects.order_by("-detected_at"),
        lambda item: [
            item.detected_at,
            item.severity,
            item.status,
            item.affected_count,
            item.users_notified_at,
        ],
    ),
    "access": (
        ["Staff", "Profile", "Case", "Page", "Reason", "When"],
        lambda: PersonalDataAccess.objects.select_related("account", "profile", "case").order_by("-at"),
        lambda item: [
            item.account,
            item.profile,
            item.case.number if item.case else "",
            item.page,
            item.reason_code,
            item.at,
        ],
    ),
}


class PrivacyView(TableView):
    page = "privacy"
    template_name = "console/privacy.html"

    def get(self, request, section):
        if section not in SECTIONS:
            raise Http404
        self.section = section
        self.title = f"Privacy: {section}"
        self.columns = SECTIONS[section][0]
        response = super().get(request)
        response.context_data["sections"] = list(SECTIONS)
        if section == "access":
            response.context_data["weekly"] = access_without_case_report()
        return response

    def rows(self):
        _, queryset, cells = SECTIONS[self.section]
        return [{"cells": cells(item)} for item in queryset()[:ROW_LIMIT]]


class ResolveRequestView(ActionView):
    page = "privacy"
    action = "resolve_request"
    title = "Resolve data request"
    form_class = forms.ResolveRequestForm

    def target(self):
        return get_object_or_404(DataRequest.objects.select_related("profile"), pk=self.kwargs["pk"])

    def describe(self, data_request):
        who = data_request.profile or "an agency"
        return f"{data_request.kind} request #{data_request.pk} from {who}: {data_request.details[:300]}"

    def perform(self, data_request, data):
        resolve_request(data_request, self.request.user, data["status"], data["resolution"])

    def done_url(self, data_request):
        return reverse("admin:console_privacy", args=["requests"])


class ReleaseHoldView(ActionView):
    page = "privacy"
    action = "release_hold"
    title = "Release legal hold"
    form_class = forms.ReasonForm

    def target(self):
        return get_object_or_404(
            LegalHold.objects.select_related("profile"), pk=self.kwargs["pk"], released_at__isnull=True
        )

    def describe(self, hold):
        return f"Release the hold on {hold.profile} ({hold.reason}). Pending erasure will then complete."

    def perform(self, hold, data):
        release_hold(hold, self.request.user, data["reason"])

    def done_url(self, hold):
        return reverse("admin:console_privacy", args=["holds"])
