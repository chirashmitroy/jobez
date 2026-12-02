import json
import time
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from apps.billing.models import Plan, Subscription
from apps.sandbox.demo.lookups import seed_workez_plans
from apps.workez_bridge.signing import request_signature

SERVICE_SECRET = "s" * 40
WEBHOOK_SECRET = "w" * 40
WORKSPACE = "0190f5a2-7c1e-7d3a-9b2e-4c5d6e7f8a9b"


def signed_call(method, path, payload=None, timestamp=None, secret=SERVICE_SECRET, remote="127.0.0.1"):
    body = json.dumps(payload).encode() if payload is not None else b""
    stamp = str(timestamp if timestamp is not None else int(time.time()))
    signature = request_signature(secret, method, path, stamp, body)
    return APIClient().generic(
        method,
        path,
        data=body,
        content_type="application/json",
        HTTP_X_WORKEZ_TIMESTAMP=stamp,
        HTTP_X_WORKEZ_SIGNATURE=signature,
        REMOTE_ADDR=remote,
    )


def workez_plan(tier="WORKEZ_TEAM", months=1):
    seed_workez_plans()
    return Plan.objects.get(tier=tier, duration_months=months)


def give_workspace_plan(profile, tier="WORKEZ_TEAM", days_left=20, workspace_ref=WORKSPACE):
    now = timezone.now()
    return Subscription.objects.create(
        profile=profile,
        plan=workez_plan(tier),
        workspace_ref=workspace_ref,
        status=Subscription.Status.ACTIVE,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=days_left),
        provider_ref=f"seed_workez_{profile.pk}_{tier}",
    )
