from django.urls import path

from apps.workez_bridge import views

urlpatterns = [
    path("checkouts/", views.CheckoutView.as_view()),
    path("quotes/", views.QuoteView.as_view()),
    path("data-access/", views.DataAccessView.as_view()),
    path("workspaces/<str:workspace_ref>/subscription/", views.WorkspaceSubscriptionView.as_view()),
]
