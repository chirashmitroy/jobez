from django.urls import path

from apps.cases import views

urlpatterns = [
    path("cases/", views.CaseListView.as_view()),
    path("cases/<int:pk>/", views.CaseDetailView.as_view()),
    path("cases/<int:pk>/statements/", views.StatementView.as_view()),
    path("cases/<int:pk>/evidence/", views.EvidenceView.as_view()),
    path("cases/<int:pk>/evidence/<int:evidence_id>/file/", views.EvidenceFileView.as_view()),
    path("cases/<int:pk>/appeal/", views.AppealView.as_view()),
    path("cases/<int:pk>/withdraw/", views.WithdrawView.as_view()),
    path("cases/<int:pk>/claim/", views.ClaimFromDisputeView.as_view()),
    path("cases/<int:pk>/claim/beneficiary/", views.BeneficiaryView.as_view()),
    path("claims/", views.ClaimCreateView.as_view()),
    path("cases/payouts/webhook/", views.PayoutWebhookView.as_view()),
]
