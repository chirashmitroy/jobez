import pytest

from apps.users.models import Account


@pytest.mark.django_db
def test_create_user_lowercases_email_and_has_no_usable_password():
    account = Account.objects.create_user(email="  Asha@Example.COM ")

    assert account.email == "asha@example.com"
    assert not account.has_usable_password()
    assert account.is_active
    assert not account.is_staff


@pytest.mark.django_db
def test_create_superuser_requires_password():
    with pytest.raises(ValueError):
        Account.objects.create_superuser(email="admin@example.com", password="")


@pytest.mark.django_db
def test_create_superuser_sets_staff_flags_and_password():
    account = Account.objects.create_superuser(email="admin@example.com", password="a-long-secret-pass")

    assert account.is_staff
    assert account.is_superuser
    assert account.check_password("a-long-secret-pass")
