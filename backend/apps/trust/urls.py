from django.urls import path

from apps.trust import views

urlpatterns = [
    path("reports/", views.ReportCreateView.as_view()),
    path("me/strikes/", views.MyStrikesView.as_view()),
    path("strikes/<int:pk>/appeal/", views.AppealCreateView.as_view()),
    path("trust/queue/", views.ModerationQueueView.as_view()),
    path("trust/queue/<str:kind>/<int:pk>/decide/", views.QueueDecisionView.as_view()),
    path("trust/appeals/<int:pk>/decide/", views.AppealDecisionView.as_view()),
    path("trust/metrics/", views.TrustMetricsView.as_view()),
]
