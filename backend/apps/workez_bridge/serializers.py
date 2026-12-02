from rest_framework import serializers

from apps.core.serializers import CleanSerializer

CHECKOUT_KINDS = ("PLAN", "WORKEZ_SEATS", "WORKEZ_SPACES", "PLUGIN_BUILD")


class CheckoutSerializer(CleanSerializer):
    kind = serializers.ChoiceField(choices=CHECKOUT_KINDS)
    profile_id = serializers.IntegerField(min_value=1)
    workspace_ref = serializers.CharField(max_length=36)
    plan_code = serializers.CharField(max_length=40, required=False, default="")
    coupon_code = serializers.CharField(max_length=40, required=False, default="")
    quantity = serializers.IntegerField(min_value=1, max_value=100, required=False, default=1)
    quote_ref = serializers.CharField(max_length=64, required=False, default="")


class QuoteSerializer(CleanSerializer):
    quote_ref = serializers.CharField(max_length=64)
    profile_id = serializers.IntegerField(min_value=1)
    workspace_ref = serializers.CharField(max_length=36)
    tier = serializers.CharField(max_length=20)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=1)
    description = serializers.CharField(max_length=300)
    expires_at = serializers.DateTimeField()


class QuoteOutputSerializer(CleanSerializer):
    quote_ref = serializers.CharField(read_only=True)
    tier = serializers.CharField(read_only=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)
    paid_at = serializers.DateTimeField(read_only=True)


class DataAccessSerializer(CleanSerializer):
    staff_profile_id = serializers.IntegerField(min_value=1)
    owner_profile_id = serializers.IntegerField(min_value=1)
    workspace_ref = serializers.CharField(max_length=36)
    page = serializers.CharField(max_length=100)
    reason = serializers.CharField(max_length=200)
