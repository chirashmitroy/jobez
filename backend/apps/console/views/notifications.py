from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.console import forms
from apps.console.views.base import ROW_LIMIT, ActionView, TableView, cell_link
from apps.notifications.broadcasts import approve_broadcast
from apps.notifications.models import Broadcast, NotificationDelivery, NotificationTemplate


class DeliveryLogView(TableView):
    page = "notifications"
    title = "Notification delivery log"
    columns = ["Recipient", "Template", "Channel", "Status", "Attempts", "Sent"]
    template_name = "console/notifications.html"

    def rows(self):
        deliveries = NotificationDelivery.objects.select_related("notification__recipient").order_by(
            "-created_at"
        )
        query = self.request.GET.get("q", "").strip()[:80]
        if query:
            deliveries = deliveries.filter(notification__template_key__icontains=query)
        return [
            {
                "cells": [
                    item.notification.recipient,
                    item.notification.template_key,
                    item.channel,
                    item.status,
                    item.attempts,
                    item.sent_at,
                ]
            }
            for item in deliveries[:ROW_LIMIT]
        ]


class TemplateListView(TableView):
    page = "notifications"
    title = "Notification templates"
    columns = ["Key", "Category", "Channels", "Mandatory", "Active"]

    def rows(self):
        return [
            {
                "cells": [
                    cell_link(
                        item.key, reverse("admin:notifications_notificationtemplate_change", args=[item.pk])
                    ),
                    item.category,
                    ", ".join(item.channels),
                    item.is_mandatory,
                    item.is_active,
                ]
            }
            for item in NotificationTemplate.objects.order_by("key")
        ]


class BroadcastListView(TableView):
    page = "notifications"
    title = "Broadcasts"
    columns = ["Title", "Segment", "Status", "Created by", "Approve"]

    def rows(self):
        broadcasts = Broadcast.objects.select_related("created_by").order_by("-created_at")[:ROW_LIMIT]
        return [
            {
                "cells": [
                    item.title,
                    item.segment,
                    item.status,
                    item.created_by,
                    cell_link("Approve", reverse("admin:console_approve_broadcast", args=[item.pk]))
                    if item.status == Broadcast.Status.DRAFT
                    else "",
                ]
            }
            for item in broadcasts
        ]


class ApproveBroadcastView(ActionView):
    page = "notifications"
    action = "approve_broadcast"
    title = "Approve broadcast"
    form_class = forms.ConfirmForm

    def target(self):
        return get_object_or_404(Broadcast, pk=self.kwargs["pk"])

    def describe(self, broadcast):
        return f"Send “{broadcast.title}” to segment {broadcast.segment}. A second person must approve."

    def perform(self, broadcast, data):
        approve_broadcast(broadcast, self.request.user)

    def done_url(self, broadcast):
        return reverse("admin:console_broadcasts")
