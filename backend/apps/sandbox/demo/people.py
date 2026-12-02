import math
from datetime import timedelta

from django.utils import timezone

from apps.billing.models import Subscription
from apps.billing.tests.factories import plan_for
from apps.market.models import ProfileSkill
from apps.users.models import Account, Profile, WorkArea

DEMO_DOMAIN = "demo.fmc.local"
SATELLITE = (23.0300, 72.5170)
KM_PER_DEGREE = 111.32


def demo_email(key: str) -> str:
    return f"{key}@{DEMO_DOMAIN}"


def point_at(origin, distance_km: float, bearing_degrees: float):
    bearing = math.radians(bearing_degrees)
    lat = origin[0] + distance_km * math.cos(bearing) / KM_PER_DEGREE
    lng = origin[1] + distance_km * math.sin(bearing) / (KM_PER_DEGREE * math.cos(math.radians(origin[0])))
    return round(lat, 6), round(lng, 6)


def give_plan(profile: Profile, tier: str = "STANDARD") -> Subscription:
    now = timezone.now()
    return Subscription.objects.create(
        profile=profile,
        plan=plan_for(tier, 12),
        status=Subscription.Status.ACTIVE,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=364),
        provider_ref=f"demo_{profile.pk}",
    )


def make_person(key, first_name, last_name, days_old=200, phone=True, kyc=False, work_mode="BOTH", plan=True):
    account = Account.objects.create_user(email=demo_email(key))
    account.date_joined = timezone.now() - timedelta(days=days_old)
    account.save(update_fields=["date_joined"])
    profile = account.profile
    profile.first_name = first_name
    profile.last_name = last_name
    profile.work_mode = work_mode
    if phone:
        profile.phone = f"+9190{account.pk:08d}"
        profile.phone_verified_at = account.date_joined
    if kyc:
        profile.kyc_status = Profile.KycStatus.VERIFIED
        profile.kyc_verified_at = account.date_joined
        profile.kyc_verified_name = f"{first_name} {last_name}"
        profile.kyc_provider_ref = "demo-kyc"
    profile.save()
    if plan:
        give_plan(profile)
    return profile


def add_area(profile: Profile, label: str, point, radius_km: float) -> WorkArea:
    return WorkArea.objects.create(
        profile=profile, label=label, latitude=point[0], longitude=point[1], radius_km=radius_km
    )


def add_skills(profile: Profile, skills: dict, years: dict) -> None:
    for name, value in years.items():
        ProfileSkill.objects.create(profile=profile, skill=skills[name], years_experience=value)
