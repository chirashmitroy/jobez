from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.signals import profile_ranking_inputs_changed
from apps.market.tests.factories import SkillFactory, give_skill


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, "SELF"),
        ({"has_document": True}, "DOCUMENT"),
        ({"has_document": True, "assessed_until": "future"}, "ASSESSED"),
        ({"assessed_until": "past", "has_document": True}, "DOCUMENT"),
        ({"has_confirmed_credential": True, "assessed_until": "future"}, "CONFIRMED"),
        ({"platform_verified": True, "has_confirmed_credential": True}, "PLATFORM"),
    ],
)
def test_skill_level(profile, fields, expected):
    if fields.get("assessed_until") == "future":
        fields["assessed_until"] = timezone.now() + timedelta(days=30)
    if fields.get("assessed_until") == "past":
        fields["assessed_until"] = timezone.now() - timedelta(days=1)

    assert give_skill(profile, SkillFactory(), **fields).level == expected


@pytest.mark.django_db(transaction=True)
def test_add_skill_announces_ranking_inputs(client_for):
    from apps.users.tests.factories import make_profile

    profile = make_profile()
    client = client_for(profile)
    received = []
    profile_ranking_inputs_changed.connect(
        lambda sender, profile, **kwargs: received.append(profile.pk), weak=False
    )
    skill = SkillFactory()

    response = client.post("/api/me/skills/", {"skill": skill.pk, "years_experience": "4.5"}, format="json")

    assert response.status_code == 201
    assert response.json()["level"] == "SELF"
    assert received == [profile.pk]


@pytest.mark.django_db
def test_duplicate_skill_refused(signed_in):
    skill = SkillFactory()
    signed_in.post("/api/me/skills/", {"skill": skill.pk, "years_experience": "1"}, format="json")

    response = signed_in.post("/api/me/skills/", {"skill": skill.pk, "years_experience": "2"}, format="json")

    assert response.json() == {"detail": "You already added this skill."}


@pytest.mark.django_db
def test_years_bounded(signed_in):
    response = signed_in.post(
        "/api/me/skills/", {"skill": SkillFactory().pk, "years_experience": "60"}, format="json"
    )

    assert response.status_code == 400
