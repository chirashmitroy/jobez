from django.conf import settings
from django.urls import path

from apps.users import views

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view()),
    path("auth/jwks/", views.JwksView.as_view()),
    path("auth/google/", views.GoogleSignInView.as_view()),
    path("auth/refresh/", views.RefreshView.as_view()),
    path("auth/logout/", views.LogoutView.as_view()),
    path("auth/me/", views.MeView.as_view()),
    path("me/phone/send-otp/", views.PhoneSendOtpView.as_view()),
    path("me/phone/verify/", views.PhoneVerifyView.as_view()),
    path("me/kyc/start/", views.KycStartView.as_view()),
    path("me/kyc/complete/", views.KycCompleteView.as_view()),
    path("me/gstin/verify/", views.GstinVerifyView.as_view()),
    path("me/work-areas/", views.WorkAreaListView.as_view()),
    path("me/work-areas/<int:pk>/", views.WorkAreaDetailView.as_view()),
    path("me/portfolio/", views.PortfolioListView.as_view()),
    path("me/portfolio/<int:pk>/", views.PortfolioDetailView.as_view()),
    path("localities/", views.LocalityListView.as_view()),
]

if settings.DEBUG and settings.ENABLE_DEV_ENDPOINTS:
    urlpatterns.append(path("auth/dev-login/", views.DevLoginView.as_view()))
