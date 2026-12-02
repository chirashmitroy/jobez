from datetime import timedelta

from django.db.models import Count
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from apps.billing.models import Payment, Refund
from apps.cases.models import Case, Payout
from apps.console.permissions import is_cybercell_only
from apps.console.views.base import ConsoleView
from apps.privacy.models import DataRequest
from apps.trust.selectors import moderation_queue
from apps.users.models import Account
from apps.verification.models import VerificationCase

OPEN_CASE_STATUSES = [status for status in Case.Status.values if status not in ("DECIDED", "CLOSED")]


def dashboard_numbers() -> dict:
    now = timezone.now()
    today = timezone.localdate()
    open_cases = Case.objects.filter(status__in=OPEN_CASE_STATUSES)
    queue = moderation_queue()
    return {
        "cases_by_kind": list(open_cases.values("kind").annotate(total=Count("id")).order_by("kind")),
        "cases_overdue": open_cases.filter(sla_due_at__lt=now).count(),
        "moderation_queue": sum(len(items) for items in queue.values()),
        "verification_queue": VerificationCase.objects.filter(status__in=["QUEUED", "IN_REVIEW"]).count(),
        "pending_refunds": Refund.objects.filter(status="REQUESTED").count(),
        "pending_payouts": Payout.objects.filter(status__in=["PENDING_APPROVAL", "APPROVED"]).count(),
        "requests_due_soon": DataRequest.objects.filter(
            status__in=["RECEIVED", "IN_PROGRESS"], due_at__lte=now + timedelta(days=7)
        ).count(),
        "sign_ups_today": Account.objects.filter(date_joined__date=today).count(),
        "payments_today": Payment.objects.filter(status="CAPTURED", captured_at__date=today).count(),
    }


class DashboardView(ConsoleView):
    page = "dashboard"
    title = "Dashboard"
    template_name = "console/dashboard.html"

    def dispatch(self, request, *args, **kwargs):
        if is_cybercell_only(request.user):
            return redirect(reverse("admin:console_cases"))
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return self.render({"numbers": dashboard_numbers()})
