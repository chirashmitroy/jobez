from apps.trust.models import Flag
from apps.trust.services.devices import record_sighting
from apps.trust.services.ramp import open_flag


def on_profile_signed_in(sender, profile, device_hash, ip_hash, **kwargs):
    record_sighting(profile, device_hash, ip_hash)


def on_kyc_name_mismatch(sender, profile, **kwargs):
    open_flag(
        profile,
        Flag.Kind.KYC_MISMATCH,
        {"reason": "KYC name does not match profile name"},
        f"kyc:{profile.pk}",
    )


def on_chargeback_received(sender, profile, payment, **kwargs):
    open_flag(profile, Flag.Kind.CHARGEBACK, {"payment_id": payment.pk}, f"chargeback:{payment.pk}")


def on_upload_infected(sender, profile, file_name, **kwargs):
    open_flag(profile, Flag.Kind.INFECTED_UPLOAD, {"file": file_name}, f"infected:{file_name}")
