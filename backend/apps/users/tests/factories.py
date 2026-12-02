import factory
from django.utils import timezone

from apps.users.models import Account, Locality, Profile, WorkArea


class AccountFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Account
        skip_postgeneration_save = True

    email = factory.Sequence(lambda number: f"person{number}@example.com")

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return model_class.objects.create_user(*args, **kwargs)


def make_profile(first_name="Asha", last_name="Patel", phone_verified=True, **fields):
    account = AccountFactory()
    profile = account.profile
    profile.first_name = first_name
    profile.last_name = last_name
    if phone_verified:
        profile.phone = f"+9198{account.pk:08d}"
        profile.phone_verified_at = timezone.now()
    for name, value in fields.items():
        setattr(profile, name, value)
    profile.save()
    return profile


class LocalityFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Locality

    name = factory.Sequence(lambda number: f"Locality {number}")
    city = "Ahmedabad"
    latitude = "23.036500"
    longitude = "72.561100"
    default_radius_km = "10.00"


class WorkAreaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WorkArea

    profile = factory.LazyFunction(lambda: make_profile())
    label = "Home"
    latitude = "23.036500"
    longitude = "72.561100"
    radius_km = "10.00"


__all__ = ["AccountFactory", "LocalityFactory", "Profile", "WorkAreaFactory", "make_profile"]
