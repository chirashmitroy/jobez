import json
import zipfile
from io import BytesIO

import pytest

from apps.interactions.services import decide_application
from apps.interactions.tests.factories import make_application
from apps.market.tests.factories import make_project
from apps.privacy.export import export_archive, export_data
from apps.privacy.models import Processor
from apps.users.tests.factories import make_profile
from apps.workez_bridge.models import OutboundEvent
from apps.workez_bridge.tests.helpers import WORKSPACE, give_workspace_plan


def accept_application(client, django_capture_on_commit_callbacks):
    project = make_project(client, title="Clinic booking app")
    application = make_application(project, make_profile(first_name="Ravi"), status="SHORTLISTED")
    with django_capture_on_commit_callbacks(execute=True):
        decide_application(application, "ACCEPTED", client)
    return application


@pytest.mark.django_db
def test_accepted_application_reaches_the_clients_workspace(
    profile, sent, django_capture_on_commit_callbacks
):
    give_workspace_plan(profile)

    application = accept_application(profile, django_capture_on_commit_callbacks)

    event = json.loads(sent[0]["body"])
    assert event["type"] == "marketplace.application_accepted"
    assert event["workspace_ref"] == WORKSPACE
    assert event["data"] == {
        "application_id": application.pk,
        "client_profile_id": profile.pk,
        "provider_profile_id": application.applicant_id,
        "project_title": "Clinic booking app",
    }


@pytest.mark.django_db
def test_clients_without_a_workspace_send_nothing(profile, sent, django_capture_on_commit_callbacks):
    accept_application(profile, django_capture_on_commit_callbacks)

    assert sent == []
    assert not OutboundEvent.objects.exists()


@pytest.mark.django_db
def test_processor_register_lists_the_workez_language_model():
    assert Processor.objects.filter(name="Work-Ez assistant language model provider").exists()


@pytest.mark.django_db
def test_privacy_export_links_to_the_workez_export(profile):
    give_workspace_plan(profile)

    links = export_data(profile)["billing"]["workez_workspaces"]
    summary = zipfile.ZipFile(BytesIO(export_archive(profile))).read("summary.html").decode()

    assert links == [
        {"workspace_ref": WORKSPACE, "export_url": f"https://workez.test/w/{WORKSPACE}/privacy/export"}
    ]
    assert links[0]["export_url"] in summary


@pytest.mark.django_db
def test_privacy_export_has_no_workez_links_for_marketplace_only_users(profile):
    assert export_data(profile)["billing"]["workez_workspaces"] == []
