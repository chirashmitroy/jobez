from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.cases.models import Case, CaseAccess, CaseEvidence, ClaimAssessment
from apps.cases.selectors.timeline import build_timeline
from apps.cases.services import assessment, cybercell, flow
from apps.cases.services.evidence import add_statement
from apps.cases.services.snapshot import take_snapshot
from apps.console import forms
from apps.console.permissions import can_approve_claim, can_decide_case, can_do, roles_of, visible_cases
from apps.console.roles import CYBERCELL
from apps.console.views.base import ROW_LIMIT, ActionView, ConsoleView, TableView, cell_link
from apps.core.downloads import private_file_response
from apps.core.scanning import require_clean
from apps.privacy.services.access import record_data_access


def console_role(account) -> str:
    return CYBERCELL if CYBERCELL in roles_of(account) else "STAFF"


class CaseScopeMixin:
    def case(self) -> Case:
        found = visible_cases(self.request.user, self.ip()).filter(pk=self.kwargs["pk"]).first()
        if found is None:
            raise Http404
        return found

    def log(self, case: Case, action: str, page: str) -> None:
        user = self.request.user
        cybercell.log_access(case, user, console_role(user), action, self.ip())
        for profile in (case.complainant, case.respondent):
            if profile is not None:
                record_data_access(user, profile, page, self.ip(), case)


class CaseListView(TableView):
    page = "cases"
    title = "Cases"
    columns = ["Number", "Kind", "Status", "Priority", "Complainant", "SLA due"]
    template_name = "console/cases.html"

    def rows(self):
        cases = visible_cases(self.request.user, self.ip()).select_related("complainant")
        form = forms.CaseFilterForm(self.request.GET)
        if form.is_valid():
            filters = {key: value for key, value in form.cleaned_data.items() if value}
            cases = cases.filter(**filters)
        return [
            {
                "cells": [
                    cell_link(case.number, reverse("admin:console_case", args=[case.pk])),
                    case.kind,
                    case.status,
                    case.priority,
                    case.complainant,
                    case.sla_due_at,
                ]
            }
            for case in cases.order_by("-created_at")[:ROW_LIMIT]
        ]

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        response.context_data["filter_form"] = forms.CaseFilterForm(request.GET)
        return response


def timeline_filters(params) -> dict:
    keys = ("money_only", "communication_only", "from_creation")
    filters = {key: True for key in keys if params.get(key)}
    if params.get("source"):
        filters["source"] = params["source"][:30]
    return filters


class CaseDetailView(CaseScopeMixin, ConsoleView):
    page = "cases"
    title = "Case"
    template_name = "console/case.html"

    def get(self, request, pk):
        case = self.case()
        self.log(case, CaseAccess.Action.VIEW, "case")
        user = request.user
        return self.render(
            {
                "case": case,
                "timeline": build_timeline(case, timeline_filters(request.GET)),
                "statements": case.statements.order_by("created_at"),
                "evidence": case.evidence.order_by("created_at"),
                "assessment": ClaimAssessment.objects.filter(case=case).first(),
                "payouts": case.payouts.order_by("-created_at"),
                "referrals": case.referrals.select_related("agency").order_by("-referred_at"),
                "can_decide": can_decide_case(user, case),
                "can_assess": can_do(user, "assess") and case.kind == Case.Kind.CLAIM,
                "can_approve": can_approve_claim(user, case),
                "can_refer": can_do(user, "refer"),
                "can_note": can_do(user, "note"),
                "is_officer": console_role(user) == CYBERCELL,
            }
        )


class EvidenceDownloadView(CaseScopeMixin, ConsoleView):
    page = "cases"

    def get(self, request, pk, evidence_id):
        case = self.case()
        item = get_object_or_404(CaseEvidence, pk=evidence_id, case=case)
        require_clean(item.scan_status)
        self.log(case, CaseAccess.Action.DOWNLOAD, "case_evidence")
        return private_file_response(item.file, item.file_name or f"evidence-{item.pk}")


class PackDownloadView(CaseScopeMixin, ConsoleView):
    page = "cases"

    def get(self, request, pk):
        case = self.case()
        referral = case.referrals.exclude(pack="").order_by("-referred_at").first()
        if console_role(request.user) == CYBERCELL:
            referral = (
                cybercell.officer_referrals(request.user, self.ip())
                .filter(case=case)
                .exclude(pack="")
                .first()
            )
        if referral is None:
            raise Http404
        self.log(case, CaseAccess.Action.EXPORT, "case_pack")
        return private_file_response(referral.pack, f"{case.number}-evidence-pack.zip")


class CaseActionView(CaseScopeMixin, ActionView):
    page = "cases"
    title = "Confirm case action"
    descriptions = {
        "decide": "Record the decision. Parties are notified and penalties apply.",
        "assess": "Record the claim assessment. The recommended percent is computed from the evidence.",
        "approve": "Approve the claim decision. Above the threshold a second approver is needed.",
        "reject_fraud": "Reject the claim as fraudulent. The claimant is banned and a scam case opens.",
        "refer": "Refer the case to a cyber cell agency and build the signed evidence pack.",
        "note": "Add an internal note. Parties never see it.",
        "snapshot": "Take a fresh frozen snapshot of everything about the parties.",
    }
    forms_by_action = {
        "decide": forms.DecideForm,
        "assess": forms.AssessForm,
        "approve": forms.ConfirmForm,
        "reject_fraud": forms.ReasonForm,
        "refer": forms.ReferForm,
        "note": forms.NoteForm,
        "snapshot": forms.ConfirmForm,
    }

    @property
    def form_class(self):
        return self.forms_by_action[self.action]

    def target(self):
        return self.case()

    def describe(self, case):
        return f"{self.descriptions[self.action]} Case {case.number} ({case.kind}, {case.status})."

    def perform(self, case, data):
        staff = self.request.user
        if self.action == "decide":
            flow.decide(case, data["outcome"], data["reason"], staff, data["fraud_suspected"])
        elif self.action == "assess":
            ticks = {"payment_verified": data["payment_verified"]}
            assessment.assess_claim(
                case,
                staff,
                ticks,
                data["proposed"],
                data["reason"],
                data["approved_percent"],
                data["override_reason"],
            )
        elif self.action == "approve":
            assessment.approve_claim(case, staff)
        elif self.action == "reject_fraud":
            assessment.reject_as_fraudulent(case, staff, data["reason"])
        elif self.action == "refer":
            cybercell.refer_case(case, data["agency"], staff, data["complaint_number"], data["fir_number"])
        elif self.action == "note":
            self.add_note(case, data["body"])
        else:
            take_snapshot(case.pk, staff)

    def add_note(self, case, body):
        if console_role(self.request.user) == CYBERCELL:
            cybercell.officer_note(self.request.user, case.pk, self.ip(), body)
        else:
            add_statement(case, self.request.user, body, "STAFF_ONLY")

    def done_url(self, case):
        return reverse("admin:console_case", args=[case.pk])
