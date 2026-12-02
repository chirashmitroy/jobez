from django.urls import path

from apps.privacy import views

urlpatterns = [
    path("auth/consent/", views.ConsentView.as_view()),
    path("privacy/info/", views.PrivacyInfoView.as_view()),
    path("me/consents/", views.MyConsentsView.as_view()),
    path("me/nominee/", views.NomineeView.as_view()),
    path("privacy/requests/", views.DataRequestListView.as_view()),
    path("privacy/requests/<int:pk>/cancel/", views.DataRequestCancelView.as_view()),
    path("privacy/requests/<int:pk>/download/", views.DataRequestDownloadView.as_view()),
]
