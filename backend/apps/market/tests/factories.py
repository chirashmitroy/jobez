from datetime import timedelta

import factory
from django.utils import timezone

from apps.market.models import Industry, ProfileSkill, Project, ProjectRequirement, ProjectType, Skill


class ProjectTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProjectType
        django_get_or_create = ["slug"]

    name = factory.Sequence(lambda number: f"Type {number}")
    slug = factory.Sequence(lambda number: f"type-{number}")


class IndustryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Industry
        django_get_or_create = ["slug"]

    name = factory.Sequence(lambda number: f"Industry {number}")
    slug = factory.Sequence(lambda number: f"industry-{number}")


class SkillFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Skill
        django_get_or_create = ["slug"]

    name = factory.Sequence(lambda number: f"Skill {number}")
    slug = factory.Sequence(lambda number: f"skill-{number}")
    is_technical = True


def make_project(owner, requirements=(), **fields):
    values = {
        "title": "Showroom interior fit-out",
        "description": "Fit out a 2,000 sq ft showroom.",
        "project_type": ProjectTypeFactory(),
        "industry": IndustryFactory(),
        "work_mode": Project.WorkMode.ONSITE,
        "latitude": "23.030000",
        "longitude": "72.517000",
        "payment_amount": "250000.00",
        "deadline": timezone.localdate() + timedelta(days=45),
    }
    values.update(fields)
    project = Project.objects.create(owner=owner, **values)
    for skill, is_mandatory, min_years in requirements:
        ProjectRequirement.objects.create(
            project=project, skill=skill, is_mandatory=is_mandatory, min_years=min_years
        )
    return project


def give_skill(profile, skill, years="3.0", **fields):
    return ProfileSkill.objects.create(profile=profile, skill=skill, years_experience=years, **fields)
