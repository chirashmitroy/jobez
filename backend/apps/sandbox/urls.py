from django.urls import path

from apps.sandbox.views import assessments, gateway, identity, pages

urlpatterns = [
    path("", pages.index),
    path("reset/", pages.reset),
    path("webhooks/<int:delivery_id>/replay/", pages.replay),
    path("api/orders/", gateway.create_order),
    path("api/payments/<str:payment_id>/", gateway.payment_status),
    path("api/payments/<str:payment_id>/refund/", gateway.refund_payment),
    path("api/payouts/", gateway.create_payout),
    path("api/fund-accounts/validate/", gateway.validate_fund_account),
    path("checkout/<str:order_id>/", gateway.checkout),
    path("payments/", gateway.payments_page),
    path("payouts/", gateway.payouts_page),
    path("digilocker/authorize/", identity.digilocker_authorize),
    path("digilocker/token/", identity.digilocker_token),
    path("digilocker/files/", identity.digilocker_files),
    path("api/kyc/sessions/", identity.kyc_create_session),
    path("kyc/session/<int:session_id>/", identity.kyc_session),
    path("kyc/result/", identity.kyc_result),
    path("api/sms/", identity.send_sms),
    path("sms/", identity.sms_inbox),
    path("api/gstin/<str:gstin>/", identity.gstin_lookup),
    path("captcha/", identity.captcha),
    path("api/assessments/invite/", assessments.invite),
    path("assessments/<str:provider_ref>/", assessments.take_test),
]
