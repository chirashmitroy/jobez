from django.urls import path

from apps.ranking import views

urlpatterns = [
    path("projects/<int:pk>/applicants/", views.ApplicantsView.as_view()),
    path("projects/<int:pk>/applicants/<int:application_id>/score/", views.ScoreBreakdownView.as_view()),
    path("projects/<int:pk>/rescore/", views.RescoreView.as_view()),
    path("profiles/<int:pk>/", views.PublicProfileView.as_view()),
]
