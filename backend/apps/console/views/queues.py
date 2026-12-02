from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.cases.services.opening import escalate_report
from apps.console import forms
from apps.console.views.base import ROW_LIMIT, ActionView, TableView, cell_link
from apps.trust.models import Flag, Report, RiskAssessment
from apps.trust.selectors import moderation_queue
from apps.trust.services.moderation import decide_queue_item
from apps.verification.models import VerificationCase

QUEUE_MODELS = {"report": Report, "held": RiskAssessment, "flag": Flag}


class ModerationQueueView(TableView):
    page = "moderation"
    title = "Moderation queue"
    columns = ["Item", "Who", "Details", "Since", "Escalate"]

    def item_row(self, kind, item, who, details):
        decide = reverse("admin:console_moderate", args=[kind, item.pk])
        escalate = (
            cell_link("Escalate to case", reverse("admin:console_escalate", args=[item.pk]))
            if kind == "report"
            else ""
        )
        return {"cells": [cell_link(f"{kind} #{item.pk}", decide), who, details, item.created_at, escalate]}

    def rows(self):
        queue = moderation_queue()
        rows = [self.item_row("report", item, item.target_profile, item.reason) for item in queue["reports"]]
        rows += [
            self.item_row("held", item, item.author, ", ".join(item.reasons))
            for item in queue["held_content"]
        ]
        rows += [self.item_row("flag", item, item.profile, item.kind) for item in queue["flags"]]
        return rows


class ModerateView(ActionView):
    page = "moderation"
    action = "moderate"
    title = "Decide queue item"
    form_class = forms.ModerateForm

    def target(self):
        model = QUEUE_MODELS.get(self.kwargs["kind"])
        if model is None:
            raise Http404
        return get_object_or_404(model, pk=self.kwargs["pk"])

    def describe(self, item):
        return (
            f"Decide {self.kwargs['kind']} #{item.pk}. Strike issues the next strike to the author or target."
        )

    def perform(self, item, data):
        decide_queue_item(item, data["action"], self.request.user, data["reason"])

    def done_url(self, item):
        return reverse("admin:console_moderation")


class EscalateView(ActionView):
    page = "moderation"
    action = "escalate"
    title = "Escalate report to a case"
    form_class = forms.ConfirmForm

    def target(self):
        return get_object_or_404(
            Report.objects.select_related("reporter", "target_profile"), pk=self.kwargs["pk"]
        )

    def describe(self, report):
        return f"Open a scam case from report #{report.pk} against {report.target_profile}."

    def perform(self, report, data):
        self.case = escalate_report(report, self.request.user)

    def done_url(self, report):
        return reverse("admin:console_case", args=[self.case.pk])


class VerificationQueueView(TableView):
    page = "verification"
    title = "Verification queue"
    columns = ["Case", "Credential", "Status", "Method", "Since"]

    def rows(self):
        cases = VerificationCase.objects.filter(status__in=["QUEUED", "IN_REVIEW"]).select_related(
            "credential"
        )
        return [
            {
                "cells": [
                    cell_link(
                        f"#{case.pk}", reverse("admin:verification_verificationcase_change", args=[case.pk])
                    ),
                    case.credential.title,
                    case.status,
                    case.method,
                    case.created_at,
                ]
            }
            for case in cases.order_by("created_at")[:ROW_LIMIT]
        ]
