from django.urls import path

from apps.billing import views

urlpatterns = [
    path("billing/plans/", views.PlanListView.as_view()),
    path("billing/profile/", views.BillingProfileView.as_view()),
    path("billing/coupons/check/", views.CouponCheckView.as_view()),
    path("billing/subscriptions/", views.SubscriptionListView.as_view()),
    path("billing/subscriptions/<int:pk>/cancel/", views.SubscriptionCancelView.as_view()),
    path("billing/purchases/", views.PurchaseListView.as_view()),
    path("billing/invoices/", views.InvoiceListView.as_view()),
    path("billing/invoices/<int:pk>/pdf/", views.InvoicePdfView.as_view()),
    path("billing/credit-notes/", views.CreditNoteListView.as_view()),
    path("billing/credit-notes/<int:pk>/pdf/", views.CreditNotePdfView.as_view()),
    path("billing/refunds/", views.RefundListView.as_view()),
    path("billing/checkout/verify/", views.CheckoutVerifyView.as_view()),
    path("billing/webhook/", views.PaymentWebhookView.as_view()),
]
