from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.core.validators import validate_gstin, validate_indian_phone
from apps.users.models import Locality, PortfolioItem, Profile, WorkArea


class GoogleSignInSerializer(CleanSerializer):
    id_token = serializers.CharField(max_length=4096)


class DevLoginSerializer(CleanSerializer):
    email = serializers.EmailField()


class ProfileSerializer(CleanModelSerializer):
    email = serializers.EmailField(source="account.email", read_only=True)

    class Meta:
        model = Profile
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "avatar_url",
            "bio",
            "company_name",
            "work_mode",
            "phone",
            "kyc_status",
            "gstin",
            "standing",
            "restricted_until",
        ]
        read_only_fields = [
            "id",
            "email",
            "avatar_url",
            "phone",
            "kyc_status",
            "gstin",
            "standing",
            "restricted_until",
        ]


class PhoneSerializer(CleanSerializer):
    phone = serializers.CharField(max_length=20)

    def validate_phone(self, value):
        return validate_indian_phone(value)


class PhoneVerifySerializer(PhoneSerializer):
    otp = serializers.RegexField(r"^[0-9]{6}$", max_length=6)


class KycCompleteSerializer(CleanSerializer):
    code = serializers.CharField(max_length=500)


class GstinSerializer(CleanSerializer):
    gstin = serializers.CharField(max_length=20)

    def validate_gstin(self, value):
        return validate_gstin(value)


class LocalitySerializer(CleanModelSerializer):
    class Meta:
        model = Locality
        fields = ["id", "name", "city", "latitude", "longitude", "default_radius_km"]
        read_only_fields = fields


class WorkAreaSerializer(CleanModelSerializer):
    locality = serializers.PrimaryKeyRelatedField(
        queryset=Locality.objects.all(), required=False, allow_null=True
    )
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False
    )
    radius_km = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0.5"), max_value=100, required=False
    )

    class Meta:
        model = WorkArea
        fields = ["id", "label", "locality", "latitude", "longitude", "radius_km"]
        read_only_fields = ["id"]


class PortfolioItemSerializer(CleanModelSerializer):
    class Meta:
        model = PortfolioItem
        fields = ["id", "title", "url", "description"]
        read_only_fields = ["id"]
