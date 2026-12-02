import importlib
import io
import json

import pytest
import yaml
from django.core.management import call_command
from django.urls import clear_url_caches

import config.urls
from apps.users import urls as user_urls


def reload_urls():
    importlib.reload(user_urls)
    importlib.reload(config.urls)
    clear_url_caches()


@pytest.fixture
def dev_endpoints(settings):
    settings.DEBUG = True
    settings.ENABLE_DEV_ENDPOINTS = True
    reload_urls()
    yield
    settings.ENABLE_DEV_ENDPOINTS = False
    reload_urls()


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_api_docs_are_generated_from_real_calls(dev_endpoints, tmp_path):
    call_command("seed_demo", "--with-cases", stdout=io.StringIO())
    call_command("export_api_examples", "--out", str(tmp_path), stdout=io.StringIO())

    calls = json.loads((tmp_path / "examples.json").read_text())
    assert len(calls) >= 120
    assert not [call["path"] for call in calls if call["status"] >= 500]
    successes = {call["title"] for call in calls if call["status"] < 300}
    assert {
        "Accept the privacy notice",
        "Ranked applicants (page 1)",
        "Start a checkout",
        "Apply to a project",
    } <= successes

    collection = json.loads((tmp_path / "FindMyCoworker.postman_collection.json").read_text())
    assert sum(len(folder["item"]) for folder in collection["item"]) == len(calls)
    document = yaml.safe_load((tmp_path / "openapi.yaml").read_text())
    assert document["openapi"].startswith("3.") and "/api/projects/{pk}/applicants/" in document["paths"]
    assert "## Quick reference" in (tmp_path / "ENDPOINTS.md").read_text()
