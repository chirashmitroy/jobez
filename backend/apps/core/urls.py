from django.urls import path

from apps.core import views
from apps.core.schema import SchemaView

urlpatterns = [
    path("health/", views.health, name="health"),
    path("schema/", SchemaView.as_view(), name="schema"),
]
