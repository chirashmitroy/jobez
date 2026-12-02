import secrets

from django.contrib.auth.models import Group
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.console.roles import ALL_ROLES
from apps.users.models import Account


def staff_email(role: str, suffix: str = "") -> str:
    return f"staff-{role.lower().replace('_', '-')}{suffix}@demo.fmc.local"


def make_staff(role: str, password: str, suffix: str = "") -> Account:
    account = Account.objects.create_user(email=staff_email(role, suffix), password=password)
    account.is_staff = True
    account.save(update_fields=["is_staff"])
    account.groups.add(Group.objects.get_or_create(name=role)[0])
    TOTPDevice.objects.create(user=account, name="console", confirmed=True)
    return account


def make_staff_accounts() -> dict:
    password = secrets.token_urlsafe(12)
    accounts = {role: make_staff(role, password) for role in ALL_ROLES if role != "CYBERCELL"}
    accounts["SECOND_CLAIMS_APPROVER"] = make_staff("CLAIMS_APPROVER", password, "-2")
    return {"password": password, "accounts": accounts}


def staff_lines(staff: dict, officer: Account) -> list:
    lines = [f"Staff console logins (password {staff['password']}, sandbox only):"]
    for account in [*staff["accounts"].values(), officer]:
        device = TOTPDevice.objects.filter(user=account).first()
        totp = device.config_url if device else "set up at first sign-in"
        lines.append(f"  {account.email:<44} TOTP {totp}")
    return lines
