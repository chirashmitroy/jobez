from django.db.models import Exists, OuterRef

from apps.market.models import ProfileSkill
from apps.users.models import Profile
from apps.verification.models import Credential


def linked_credentials(profile: Profile, level=None):
    credentials = Credential.objects.filter(
        profile=profile, skills=OuterRef("skill_id"), verified_at__isnull=False, revoked_at__isnull=True
    )
    if level is not None:
        credentials = credentials.filter(level=level)
    return credentials


def refresh_skill_flags(profile: Profile) -> None:
    profile_skills = ProfileSkill.objects.filter(profile=profile).annotate(
        verified_link=Exists(linked_credentials(profile)),
        confirmed_link=Exists(linked_credentials(profile, Credential.Level.CONFIRMED)),
    )
    for profile_skill in profile_skills:
        if (profile_skill.has_document, profile_skill.has_confirmed_credential) != (
            profile_skill.verified_link,
            profile_skill.confirmed_link,
        ):
            profile_skill.has_document = profile_skill.verified_link
            profile_skill.has_confirmed_credential = profile_skill.confirmed_link
            profile_skill.save(update_fields=["has_document", "has_confirmed_credential", "updated_at"])
