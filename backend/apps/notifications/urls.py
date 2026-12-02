from django.urls import path

from apps.notifications import views

urlpatterns = [
    path("notifications/", views.NotificationListView.as_view()),
    path("notifications/read/", views.NotificationReadView.as_view()),
    path("notifications/sms/webhook/", views.SmsReportWebhookView.as_view()),
    path("me/notification-preferences/", views.PreferencesView.as_view()),
]
