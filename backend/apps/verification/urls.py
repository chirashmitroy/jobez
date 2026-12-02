from django.urls import path

from apps.verification import views

urlpatterns = [
    path("credentials/", views.CredentialListView.as_view()),
    path("credentials/<int:pk>/", views.CredentialDetailView.as_view()),
    path("credentials/<int:pk>/document/", views.CredentialDocumentView.as_view()),
    path("credentials/<int:pk>/verify/", views.CredentialVerifyView.as_view()),
    path("verification/digilocker/start/", views.DigilockerStartView.as_view()),
    path("verification/digilocker/callback/", views.DigilockerCallbackView.as_view()),
    path("verification/digilocker/import/", views.DigilockerImportView.as_view()),
    path("assessments/", views.AssessmentListView.as_view()),
    path("assessments/webhook/", views.AssessmentWebhookView.as_view()),
]
