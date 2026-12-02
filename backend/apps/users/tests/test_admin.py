import pytest
from django.conf import settings
from django.test import Client

from apps.users.models import Account


@pytest.mark.django_db
def test_axes_locks_admin_login_after_five_failures():
    Account.objects.create_superuser(email="admin@example.com", password="correct-horse-battery")
    client = Client()
    login_url = f"/{settings.ADMIN_URL}login/"

    for _ in range(5):
        client.post(login_url, {"username": "admin@example.com", "password": "wrong", "otp_token": "000000"})
    response = client.post(login_url, {"username": "admin@example.com", "password": "correct-horse-battery"})

    assert response.status_code == 429


@pytest.mark.django_db
def test_admin_requires_otp_device():
    Account.objects.create_superuser(email="admin@example.com", password="correct-horse-battery")
    client = Client()

    response = client.post(
        f"/{settings.ADMIN_URL}login/",
        {"username": "admin@example.com", "password": "correct-horse-battery", "otp_token": "123456"},
    )

    assert response.status_code == 302
    dashboard = client.get(f"/{settings.ADMIN_URL}console/", follow=True)
    assert dashboard.redirect_chain[-1][0].endswith("console/2fa/")
