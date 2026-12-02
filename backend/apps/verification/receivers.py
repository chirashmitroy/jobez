from apps.billing.models import Purchase
from apps.verification.services.assessments import invite_paid_assessment
from apps.verification.services.cases import queue_paid_case


def on_purchase_paid(sender, purchase, **kwargs):
    if purchase.kind == Purchase.Kind.VERIFICATION:
        queue_paid_case(purchase)
    if purchase.kind == Purchase.Kind.ASSESSMENT:
        invite_paid_assessment(purchase)
