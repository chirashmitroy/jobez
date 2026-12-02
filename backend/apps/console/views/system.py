from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from apps.console.permissions import can_do
from apps.console.views.base import ConsoleView, TableView
from apps.core.audit import all_streams, append_audit, verify_chain
from apps.core.models import AuditEntry

CONFIG_MODELS = [
    ("Ranking config", "ranking", "rankingconfig"),
    ("Risk rules", "trust", "riskrule"),
    ("Retention rules", "privacy", "retentionrule"),
    ("Notification templates", "notifications", "notificationtemplate"),
    ("Plans", "billing", "plan"),
    ("Coupons", "billing", "coupon"),
    ("Cyber cell agencies", "cases", "cybercellagency"),
    ("Processors", "privacy", "processor"),
]
CLAIM_POLICY_SETTINGS = [
    "CLAIM_WINDOW_DAYS",
    "CLAIM_CAP_PER_CLAIM",
    "CLAIM_CAP_PER_YEAR",
    "CLAIM_MIN_PERCENT",
    "CLAIM_MAX_PERCENT",
    "CLAIM_SECOND_APPROVAL_AMOUNT",
    "CYBERCELL_REQUIRED_AMOUNT",
    "PAYOUTS_PAUSED",
]


class ConfigView(ConsoleView):
    page = "config"
    title = "Configuration"
    template_name = "console/config.html"

    def get(self, request):
        links = [(label, reverse(f"admin:{app}_{model}_changelist")) for label, app, model in CONFIG_MODELS]
        policy = [(name, getattr(settings, name)) for name in CLAIM_POLICY_SETTINGS]
        return self.render({"links": links, "policy": policy})


class AuditView(TableView):
    page = "audit"
    title = "Audit log"
    columns = ["#", "Action", "Actor", "Target", "Data", "When"]
    template_name = "console/audit.html"

    def stream(self) -> str:
        return self.request.GET.get("stream", "")[:100]

    def rows(self):
        entries = (
            AuditEntry.objects.filter(stream=self.stream())
            .select_related("actor")
            .order_by("-sequence")[:200]
        )
        return [
            {
                "cells": [
                    entry.sequence,
                    entry.action,
                    entry.actor,
                    f"{entry.target_type}:{entry.target_id}",
                    entry.data,
                    entry.created_at,
                ]
            }
            for entry in entries
        ]

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        response.context_data.update({"streams": list(all_streams()), "stream": self.stream()})
        return response

    def post(self, request):
        if not can_do(request.user, "verify_audit"):
            raise PermissionDenied
        stream = request.POST.get("stream", "")[:100]
        broken_at = verify_chain(stream)
        append_audit(
            "staff", request.user, "audit.verified", None, {"stream": stream, "broken_at": broken_at}
        )
        if broken_at is None:
            messages.success(request, f"Chain {stream} verified.")
        else:
            messages.error(request, f"Chain {stream} is broken at entry {broken_at}.")
        return redirect(f"{reverse('admin:console_audit')}?stream={stream}")
