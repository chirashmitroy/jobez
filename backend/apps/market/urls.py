from django.urls import path

from apps.market import views
from apps.market.models import Industry, ProjectType, Skill

urlpatterns = [
    path("projects/", views.ProjectListView.as_view()),
    path("projects/mine/", views.MyProjectsView.as_view()),
    path("projects/<int:pk>/", views.ProjectDetailView.as_view()),
    path("skills/", views.LookupView.as_view(model=Skill)),
    path("project-types/", views.LookupView.as_view(model=ProjectType)),
    path("industries/", views.LookupView.as_view(model=Industry)),
    path("me/skills/", views.MySkillListView.as_view()),
    path("me/skills/<int:pk>/", views.MySkillDetailView.as_view()),
    path("saved-searches/", views.SavedSearchListView.as_view()),
    path("saved-searches/<int:pk>/", views.SavedSearchDetailView.as_view()),
]
