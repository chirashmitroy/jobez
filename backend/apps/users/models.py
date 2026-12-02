from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models, transaction
from django.utils import timezone

from apps.core.models import BaseModel

MAX_WORK_AREAS = 5


class AccountManager(BaseUserManager):
    def create_user(self, email, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        with transaction.atomic():
            account = self.model(email=email.strip().lower(), **extra_fields)
            account.set_unusable_password()
            account.save(using=self._db)
            Profile.objects.create(account=account)
        return account

    def create_superuser(self, email, password, **extra_fields):
        if not password:
            raise ValueError("Superusers need a password.")
        with transaction.atomic():
            account = self.model(
                email=email.strip().lower(), is_staff=True, is_superuser=True, **extra_fields
            )
            account.set_password(password)
            account.save(using=self._db)
            Profile.objects.create(account=account)
        return account


class Account(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True, max_length=254)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = AccountManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class Profile(BaseModel):
    class WorkMode(models.TextChoices):
        REMOTE = "REMOTE"
        ONSITE = "ONSITE"
        BOTH = "BOTH"

    class KycStatus(models.TextChoices):
        NONE = "NONE"
        PENDING = "PENDING"
        VERIFIED = "VERIFIED"
        FAILED = "FAILED"

    class Standing(models.TextChoices):
        NORMAL = "NORMAL"
        RESTRICTED = "RESTRICTED"
        BANNED = "BANNED"

    account = models.OneToOneField(Account, on_delete=models.CASCADE, related_name="profile")
    first_name = models.CharField(max_length=80, blank=True)
    last_name = models.CharField(max_length=80, blank=True)
    avatar_url = models.URLField(max_length=500, blank=True)
    bio = models.TextField(max_length=5000, blank=True)
    company_name = models.CharField(max_length=150, blank=True)
    work_mode = models.CharField(max_length=10, choices=WorkMode.choices, default=WorkMode.BOTH)
    phone = models.CharField(max_length=13, blank=True, default="")
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    kyc_status = models.CharField(max_length=10, choices=KycStatus.choices, default=KycStatus.NONE)
    kyc_verified_at = models.DateTimeField(null=True, blank=True)
    kyc_provider_ref = models.CharField(max_length=100, blank=True)
    kyc_verified_name = models.CharField(max_length=160, blank=True)
    gstin = models.CharField(max_length=15, blank=True, default="")
    gstin_verified_at = models.DateTimeField(null=True, blank=True)
    standing = models.CharField(max_length=10, choices=Standing.choices, default=Standing.NORMAL)
    restricted_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["phone"],
                condition=models.Q(phone_verified_at__isnull=False) & ~models.Q(phone=""),
                name="profile_unique_verified_phone",
            )
        ]

    def __str__(self):
        return self.full_name or self.account.email

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def phone_verified(self):
        return self.phone_verified_at is not None

    @property
    def kyc_verified(self):
        return self.kyc_status == self.KycStatus.VERIFIED


class Locality(BaseModel):
    name = models.CharField(max_length=80)
    city = models.CharField(max_length=80)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    default_radius_km = models.DecimalField(max_digits=5, decimal_places=2, default=10)

    class Meta:
        verbose_name_plural = "localities"
        constraints = [models.UniqueConstraint(fields=["city", "name"], name="locality_city_name")]

    def __str__(self):
        return f"{self.name}, {self.city}"


class WorkArea(BaseModel):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="work_areas")
    label = models.CharField(max_length=80)
    locality = models.ForeignKey(Locality, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    radius_km = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        indexes = [models.Index(fields=["latitude", "longitude"], name="workarea_lat_lng")]

    def __str__(self):
        return self.label


class PortfolioItem(BaseModel):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="portfolio_items")
    title = models.CharField(max_length=150)
    url = models.URLField(max_length=500)
    description = models.TextField(max_length=5000, blank=True)

    def __str__(self):
        return self.title
