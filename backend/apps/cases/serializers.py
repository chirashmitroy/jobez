from django.db.models import Q
from rest_framework import serializers

from apps.cases.models import Case, CaseEvent, CaseEvidence, CaseStatement, Payout
from apps.core.fields import SafeURLField
from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.core.validators import DOCUMENT_TYPES, validate_upload
from apps.interactions.models import Application
from apps.users.models import Profile


class PartyApplicationField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        profile = self.context["profile"]
        return Application.objects.select_related("project").filter(
            Q(applicant=profile) | Q(project__owner=profile)
        )


class CaseCreateSerializer(CleanSerializer):
    kind = serializers.ChoiceField(choices=["DISPUTE", "SCAM"])
    category = serializers.ChoiceField(choices=Case.Category.choices)
    incident_date = serializers.DateField()
    amount_involved = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    summary = serializers.CharField(max_length=5000)
    application_id = PartyApplicationField(source="application", required=False, allow_null=True)
    respondent_id = serializers.PrimaryKeyRelatedField(
        queryset=Profile.objects.all(), source="respondent", required=False, allow_null=True
    )
    cybercell_ack_number = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")


class PartyCaseSerializer(CleanModelSerializer):
    complainant_name = serializers.CharField(source="complainant.full_name", read_only=True)
    respondent_name = serializers.CharField(source="respondent.full_name", read_only=True, default=None)

    class Meta:
        model = Case
        fields = [
            "id",
            "number",
            "kind",
            "status",
            "category",
            "incident_date",
            "amount_involved",
            "summary",
            "complainant_name",
            "respondent_name",
            "outcome",
            "outcome_reason",
            "decided_at",
            "created_at",
        ]
        read_only_fields = fields


class StatementSerializer(CleanModelSerializer):
    class Meta:
        model = CaseStatement
        fields = ["id", "body", "created_at"]
        read_only_fields = ["id", "created_at"]


class EvidenceCreateSerializer(CleanSerializer):
    kind = serializers.ChoiceField(choices=CaseEvidence.Kind.choices)
    file = serializers.FileField(required=False)
    link = SafeURLField(required=False, allow_blank=True, default="")
    text = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    transaction_ref = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")

    def validate_file(self, value):
        validate_upload(value, DOCUMENT_TYPES)
        return value

    def validate(self, attrs):
        if not attrs.get("file") and not attrs.get("link") and not attrs.get("text"):
            raise serializers.ValidationError("Attach a file, a link or a description.")
        if attrs["kind"] == "PAYMENT_PROOF" and not attrs.get("transaction_ref"):
            raise serializers.ValidationError("Payment proof needs the UPI or bank reference.")
        return attrs


class EvidenceSerializer(CleanModelSerializer):
    class Meta:
        model = CaseEvidence
        fields = ["id", "kind", "file_name", "link", "text", "transaction_ref", "sha256", "created_at"]
        read_only_fields = fields


class EventSerializer(CleanModelSerializer):
    class Meta:
        model = CaseEvent
        fields = ["kind", "data", "created_at"]
        read_only_fields = fields


class AppealSerializer(CleanSerializer):
    text = serializers.CharField(max_length=5000)


class ClaimCreateSerializer(CleanSerializer):
    category = serializers.ChoiceField(choices=Case.Category.choices)
    incident_date = serializers.DateField()
    amount_involved = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=1)
    summary = serializers.CharField(max_length=5000)
    application_id = PartyApplicationField(source="application", required=False, allow_null=True)
    respondent_id = serializers.PrimaryKeyRelatedField(
        queryset=Profile.objects.all(), source="respondent", required=False, allow_null=True
    )
    transaction_ref = serializers.CharField(max_length=80)
    payment_proof = serializers.FileField()
    cybercell_ack_number = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")

    def validate_payment_proof(self, value):
        validate_upload(value, DOCUMENT_TYPES)
        return value


class ClaimFromDisputeSerializer(CleanSerializer):
    amount_involved = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=1)
    transaction_ref = serializers.CharField(max_length=80)
    payment_proof = serializers.FileField()
    cybercell_ack_number = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")

    def validate_payment_proof(self, value):
        validate_upload(value, DOCUMENT_TYPES)
        return value


class BeneficiaryInputSerializer(CleanSerializer):
    name = serializers.CharField(max_length=160)
    vpa = serializers.RegexField(
        r"^[\w.\-]{2,64}@[A-Za-z]{2,32}$", required=False, allow_blank=True, default=""
    )
    account_number = serializers.RegexField(r"^\d{9,18}$", required=False, allow_blank=True, default="")
    ifsc = serializers.RegexField(r"^[A-Z]{4}0[A-Z0-9]{6}$", required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if bool(attrs["vpa"]) == bool(attrs["account_number"]):
            raise serializers.ValidationError("Give either a UPI id or a bank account.")
        if attrs["account_number"] and not attrs["ifsc"]:
            raise serializers.ValidationError("A bank account needs an IFSC code.")
        return attrs


class PayoutSerializer(CleanModelSerializer):
    masked_account = serializers.CharField(source="beneficiary.masked", read_only=True, default="")

    class Meta:
        model = Payout
        fields = ["id", "amount", "currency", "status", "masked_account", "paid_at", "created_at"]
        read_only_fields = fields
