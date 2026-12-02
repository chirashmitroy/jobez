from celery import shared_task
from django.contrib.auth import get_user_model

from apps.cases.models import CybercellReferral
from apps.cases.pack import build_evidence_pack


@shared_task(queue="default")
def build_evidence_pack_task(referral_id, staff_id):
    referral = CybercellReferral.objects.select_related("case").filter(pk=referral_id).first()
    if referral is not None:
        build_evidence_pack(referral, get_user_model().objects.filter(pk=staff_id).first())
