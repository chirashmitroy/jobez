from apps.notifications.services import notify


def on_phone_otp_requested(sender, profile, phone, otp, **kwargs):
    notify(profile, "security.otp", {}, {"phone": phone}, sms_text=f"Your JobEz code is {otp}")
