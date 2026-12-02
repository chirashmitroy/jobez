from django.apps import AppConfig


class TrustConfig(AppConfig):
    name = "apps.trust"

    def ready(self):
        from apps.core.signals import (
            chargeback_received,
            kyc_name_mismatch,
            profile_signed_in,
            upload_infected,
        )
        from apps.trust import receivers

        profile_signed_in.connect(receivers.on_profile_signed_in, dispatch_uid="trust_sign_in")
        kyc_name_mismatch.connect(receivers.on_kyc_name_mismatch, dispatch_uid="trust_kyc_mismatch")
        chargeback_received.connect(receivers.on_chargeback_received, dispatch_uid="trust_chargeback")
        upload_infected.connect(receivers.on_upload_infected, dispatch_uid="trust_upload_infected")
