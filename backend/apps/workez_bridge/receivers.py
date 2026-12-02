from django.utils import timezone

from apps.billing.models import Product, Purchase, Subscription
from apps.interactions.models import Application
from apps.workez_bridge.models import WorkezQuote
from apps.workez_bridge.selectors import owned_workspace_ref
from apps.workez_bridge.services.events import queue_event
from apps.workez_bridge.tasks import send_soon


def on_subscription_changed(sender, subscription_id, change, **kwargs):
    subscription = Subscription.objects.filter(pk=subscription_id, plan__product=Product.WORKEZ).first()
    if subscription is not None:
        send_soon([queue_event(f"subscription.{change}", subscription.workspace_ref, subscription.pk)])


def on_purchase_paid(sender, purchase, **kwargs):
    if purchase.kind != Purchase.Kind.PLUGIN_BUILD:
        return
    WorkezQuote.objects.filter(pk=purchase.target_id, paid_at__isnull=True).update(paid_at=timezone.now())
    send_soon([queue_event("plugin_purchase.paid", purchase.workspace_ref, purchase.pk)])


def on_application_status_changed(sender, application, **kwargs):
    if application.status != Application.Status.ACCEPTED:
        return
    workspace_ref = owned_workspace_ref(application.project.owner_id)
    send_soon([queue_event("marketplace.application_accepted", workspace_ref, application.pk)])
