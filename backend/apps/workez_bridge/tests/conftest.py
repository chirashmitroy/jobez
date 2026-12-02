import pytest

from apps.workez_bridge.tests.helpers import SERVICE_SECRET, WEBHOOK_SECRET


@pytest.fixture(autouse=True)
def workez_connected(settings):
    settings.WORKEZ_SERVICE_SECRET = SERVICE_SECRET
    settings.WORKEZ_WEBHOOK_SECRET = WEBHOOK_SECRET
    settings.WORKEZ_WEBHOOK_URL = "https://workez.test/api/hooks/fmc/"
    settings.WORKEZ_BASE_URL = "https://workez.test"
    return settings


@pytest.fixture
def sent(monkeypatch):
    calls = []

    class Answer:
        ok = True
        status_code = 200

    def fake_post(url, data, headers, timeout, allow_redirects):
        calls.append({"url": url, "body": data, "headers": headers})
        return Answer()

    monkeypatch.setattr("apps.workez_bridge.services.events.requests.post", fake_post)
    return calls
