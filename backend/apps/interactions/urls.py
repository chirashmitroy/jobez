from django.urls import path

from apps.interactions import views

urlpatterns = [
    path("projects/<int:pk>/apply/", views.ApplyView.as_view()),
    path("projects/<int:pk>/pass/", views.PassView.as_view()),
    path("projects/<int:pk>/complete/", views.CompleteProjectView.as_view()),
    path("projects/<int:pk>/reviews/", views.ReviewCreateView.as_view()),
    path("applications/", views.MyApplicationsView.as_view()),
    path("applications/<int:pk>/", views.ApplicationDecisionView.as_view()),
    path("applications/<int:pk>/payment-note/", views.PaymentNoteView.as_view()),
    path("profiles/<int:pk>/reviews/", views.ProfileReviewsView.as_view()),
]
