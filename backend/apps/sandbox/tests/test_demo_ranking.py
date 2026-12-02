import pytest
from django.core.cache import cache
from django.core.management import call_command

from apps.interactions.models import Application
from apps.market.models import Project
from apps.ranking.models import ApplicationScore
from apps.ranking.selectors import public_profile, ranked_page
from apps.ranking.services.scores import rising_count_key
from apps.sandbox.demo.ranking_table import memory_rows
from apps.trust.models import RiskAssessment
from apps.users.models import Profile

pytestmark = pytest.mark.slow


def person(key):
    return Profile.objects.get(account__email=f"{key}@demo.fmc.local")


def score_of(key, project):
    return ApplicationScore.objects.get(application__applicant=person(key), application__project=project)


def page_names(project, rising):
    project.rising_talent_enabled = rising
    cache.delete(rising_count_key(project.pk))
    return [item.application.applicant.first_name for item in ranked_page(project, 1, 20, 0.2)]


def check_top_of_ranking(project):
    names = page_names(project, rising=True)
    assert names[0] == "Varun"
    assert "Neha" in names[:3]
    bhavin, varun = score_of("bhavin", project), score_of("varun", project)
    assert bhavin.final_score < varun.final_score
    assert "Currently busy" in bhavin.reasons
    chetan, neha = score_of("chetan", project), score_of("neha", project)
    assert chetan.final_score < neha.final_score
    assert "Quote far below budget" in chetan.reasons


def check_rising_talent(project):
    riya = score_of("riya", project)
    assert riya.is_rising
    assert "Riya" in page_names(project, rising=True)
    assert "Riya" not in page_names(project, rising=False)


def check_lower_ranks(project):
    eligible_scores = sorted(
        ApplicationScore.objects.filter(project=project, eligible=True).values_list("final_score", flat=True)
    )
    farhan = score_of("farhan", project)
    assert farhan.eligible and not farhan.is_rising
    assert farhan.final_score < eligible_scores[len(eligible_scores) // 2]
    assert score_of("rohan", project).final_score < farhan.final_score
    ravi = score_of("ravi", project)
    assert ravi.final_score < score_of("neha", project).final_score
    assert abs(public_profile(person("ravi").pk)["rating"] - 4.0) <= 0.1


def check_fillers(project):
    low, high = score_of("riya", project).final_score, score_of("varun", project).final_score
    fillers = ApplicationScore.objects.filter(
        project=project, application__applicant__account__email__startswith="filler"
    )
    assert fillers.count() == 25
    assert all(low < item.final_score < high for item in fillers)


def check_eligibility(project):
    reasons = {key: score_of(key, project).ineligible_reason for key in ("faisal", "rekha", "manoj")}
    assert reasons == {
        "faisal": "Beyond the project's maximum distance",
        "rekha": "Works remotely only",
        "manoj": "Missing a mandatory skill",
    }
    assert score_of("wasim", project).eligible
    strict = {row.name: row for row in memory_rows(project, strict=True)}
    assert not strict["Wasim"].eligible


def check_scammer(project):
    sameer = person("sameer")
    assert not Application.objects.filter(applicant=sameer).exists()
    assert RiskAssessment.objects.filter(author=sameer, content_type="APPLICATION", decision="BLOCK").exists()


def check_remote_project(project):
    ordered = list(
        ApplicationScore.objects.filter(project=project, eligible=True)
        .order_by("-final_score")
        .values_list("application__applicant__first_name", "is_rising")
    )
    assert ordered[0][0] == "Rekha"
    assert ("Arjun", True) in ordered
    assert ordered[-1][0] == "Kunal"


@pytest.mark.django_db
def test_showcase_expectations(settings):
    settings.DEBUG = True
    call_command("seed_demo")
    showroom = Project.objects.get(title="Showroom interior fit-out")
    dashboard = Project.objects.get(title="Inventory dashboard web app")

    check_top_of_ranking(showroom)
    check_rising_talent(showroom)
    check_lower_ranks(showroom)
    check_fillers(showroom)
    check_eligibility(showroom)
    check_scammer(showroom)
    check_remote_project(dashboard)
