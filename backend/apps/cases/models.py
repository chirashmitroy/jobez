from django.conf import settings
from django.db import models

from apps.core.models import BaseModel
from apps.core.scanning import ScanStatus
from apps.core.storage import evidence_pack_upload_path, evidence_upload_path, private_storage
from apps.interactions.models import Application
from apps.market.models import Project
from apps.users.models import Profile


class Visibility(models.TextChoices):
    PARTIES = "PARTIES"
    STAFF_ONLY = "STAFF_ONLY"


class Case(BaseModel):
    class Kind(models.TextChoices):
        DISPUTE = "DISPUTE"
        SCAM = "SCAM"
        CLAIM = "CLAIM"

    class Status(models.TextChoices):
        OPEN = "OPEN"
        TRIAGE = "TRIAGE"
        AWAITING_RESPONSE = "AWAITING_RESPONSE"
        INVESTIGATING = "INVESTIGATING"
        DECISION_PENDING = "DECISION_PENDING"
        DECIDED = "DECIDED"
        CLOSED = "CLOSED"

    class Priority(models.TextChoices):
        LOW = "LOW"
        NORMAL = "NORMAL"
        HIGH = "HIGH"
        CRITICAL = "CRITICAL"

    class Category(models.TextChoices):
        NON_PAYMENT = "NON_PAYMENT"
        NON_DELIVERY = "NON_DELIVERY"
        QUALITY = "QUALITY"
        SCOPE = "SCOPE"
        CONDUCT = "CONDUCT"
        ADVANCE_FEE_FRAUD = "ADVANCE_FEE_FRAUD"
        IMPERSONATION = "IMPERSONATION"
        FAKE_PROJECT = "FAKE_PROJECT"
        PHISHING = "PHISHING"
        OTHER = "OTHER"

    class Outcome(models.TextChoices):
        NONE = "", "None"
        FAVOUR_COMPLAINANT = "FAVOUR_COMPLAINANT"
        FAVOUR_RESPONDENT = "FAVOUR_RESPONDENT"
        SPLIT = "SPLIT"
        NO_FAULT = "NO_FAULT"
        FRAUD_CONFIRMED = "FRAUD_CONFIRMED"
        NOT_FRAUD = "NOT_FRAUD"
        CLAIM_APPROVED = "CLAIM_APPROVED"
        CLAIM_REJECTED = "CLAIM_REJECTED"
        WITHDRAWN = "WITHDRAWN"

    number = models.CharField(max_length=20, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    complainant = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="cases_opened")
    respondent = models.ForeignKey(
        Profile, null=True, blank=True, on_delete=models.PROTECT, related_name="cases_against"
    )
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    application = models.ForeignKey(
        Application, null=True, blank=True, on_delete=models.SET_NULL, related_name="cases"
    )
    category = models.CharField(max_length=20, choices=Category.choices)
    incident_date = models.DateField()
    amount_involved = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    summary = models.TextField(max_length=5000)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cases_assigned",
    )
    sla_due_at = models.DateTimeField(null=True, blank=True)
    response_due_at = models.DateTimeField(null=True, blank=True)
    legal_hold = models.BooleanField(default=False)
    outcome = models.CharField(max_length=20, choices=Outcome.choices, blank=True, default="")
    outcome_reason = models.TextField(max_length=5000, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    appeal_text = models.TextField(max_length=5000, blank=True)
    appealed_at = models.DateTimeField(null=True, blank=True)
    appeal_reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    cybercell_ack_number = models.CharField(max_length=60, blank=True)
    linked_profiles = models.ManyToManyField(Profile, blank=True, related_name="+")

    class Meta:
        indexes = [
            models.Index(fields=["status", "priority", "sla_due_at"], name="case_queue"),
            models.Index(fields=["complainant", "-created_at"], name="case_complainant"),
            models.Index(fields=["respondent", "status"], name="case_respondent"),
        ]

    def __str__(self):
        return self.number


class CaseSequence(models.Model):
    year = models.PositiveSmallIntegerField(unique=True)
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.year}: {self.last_number}"


class CaseLink(models.Model):
    class Relation(models.TextChoices):
        SPAWNED = "SPAWNED"
        RELATED = "RELATED"
        DUPLICATE = "DUPLICATE"

    from_case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="links_out")
    to_case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="links_in")
    relation = models.CharField(max_length=10, choices=Relation.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["from_case", "to_case"], name="case_link_once")]

    def __str__(self):
        return f"{self.from_case_id} {self.relation} {self.to_case_id}"


class CaseStatement(models.Model):
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="statements")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PARTIES)
    body = models.TextField(max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Statement {self.pk} on {self.case_id}"


class CaseEvidence(models.Model):
    class Source(models.TextChoices):
        PARTY = "PARTY"
        STAFF = "STAFF"
        SYSTEM_SNAPSHOT = "SYSTEM_SNAPSHOT"

    class Kind(models.TextChoices):
        FILE = "FILE"
        LINK = "LINK"
        TEXT = "TEXT"
        PAYMENT_PROOF = "PAYMENT_PROOF"

    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="evidence")
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    source = models.CharField(max_length=20, choices=Source.choices)
    kind = models.CharField(max_length=15, choices=Kind.choices)
    file = models.FileField(upload_to=evidence_upload_path, storage=private_storage, blank=True)
    scan_status = models.CharField(max_length=10, choices=ScanStatus.choices, default=ScanStatus.PENDING)
    file_name = models.CharField(max_length=150, blank=True)
    link = models.URLField(max_length=500, blank=True)
    text = models.TextField(max_length=5000, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    transaction_ref = models.CharField(max_length=80, blank=True)
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PARTIES)
    withdrawn = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Evidence {self.pk} on {self.case_id}"


class CaseSnapshot(models.Model):
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="snapshots")
    taken_at = models.DateTimeField()
    data = models.JSONField()
    sha256 = models.CharField(max_length=64)
    purged = models.BooleanField(default=False)

    def __str__(self):
        return f"Snapshot {self.pk} of {self.case_id}"


class CaseEvent(models.Model):
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=40)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    data = models.JSONField(default=dict)
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.STAFF_ONLY)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["case", "created_at"], name="case_event_timeline")]

    def __str__(self):
        return f"{self.kind} on {self.case_id}"


class CaseAccess(models.Model):
    class Action(models.TextChoices):
        VIEW = "VIEW"
        DOWNLOAD = "DOWNLOAD"
        EXPORT = "EXPORT"

    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="accesses")
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    role = models.CharField(max_length=30, blank=True)
    action = models.CharField(max_length=10, choices=Action.choices)
    ip_hash = models.CharField(max_length=64, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.action} of {self.case_id}"


class ClaimAssessment(BaseModel):
    case = models.OneToOneField(Case, on_delete=models.CASCADE, related_name="claim_assessment")
    payment_verified = models.BooleanField(default=False)
    all_communication_on_platform = models.BooleanField(default=False)
    respondent_fraud_confirmed = models.BooleanField(default=False)
    claimant_established = models.BooleanField(default=False)
    reported_within_72_hours = models.BooleanField(default=False)
    cybercell_complaint_filed = models.BooleanField(default=False)
    terms_recorded = models.BooleanField(default=False)
    eligible_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    recommended_percent = models.PositiveSmallIntegerField(default=40)
    approved_percent = models.PositiveSmallIntegerField(null=True, blank=True)
    override_reason = models.TextField(max_length=2000, blank=True)
    approved_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    proposed_outcome = models.CharField(max_length=20, blank=True)
    proposed_reason = models.TextField(max_length=5000, blank=True)
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    second_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    def __str__(self):
        return f"Assessment for {self.case_id}"


class Payout(BaseModel):
    class Status(models.TextChoices):
        PENDING_APPROVAL = "PENDING_APPROVAL"
        APPROVED = "APPROVED"
        PROCESSING = "PROCESSING"
        PAID = "PAID"
        FAILED = "FAILED"
        REVERSED = "REVERSED"

    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="payouts")
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="payouts")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    beneficiary = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_APPROVAL)
    gateway_payout_id = models.CharField(max_length=60, blank=True, db_index=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    second_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Payout {self.amount} [{self.status}]"


class CybercellAgency(BaseModel):
    name = models.CharField(max_length=160, unique=True)
    state = models.CharField(max_length=60)
    contact_email = models.EmailField()
    allowed_networks = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class CybercellOfficer(BaseModel):
    account = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cybercell"
    )
    agency = models.ForeignKey(CybercellAgency, on_delete=models.PROTECT, related_name="officers")
    expires_at = models.DateTimeField()

    def __str__(self):
        return f"Officer {self.account_id} of {self.agency}"


class CybercellReferral(BaseModel):
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="referrals")
    agency = models.ForeignKey(CybercellAgency, on_delete=models.PROTECT, related_name="referrals")
    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    complaint_number = models.CharField(max_length=60, blank=True)
    fir_number = models.CharField(max_length=60, blank=True)
    referred_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    referred_at = models.DateTimeField(auto_now_add=True)
    pack = models.FileField(storage=private_storage, upload_to=evidence_pack_upload_path, blank=True)
    pack_sha256 = models.CharField(max_length=64, blank=True)
    access_expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["agency", "access_expires_at"], name="referral_agency_expiry")]

    def __str__(self):
        return f"Referral of {self.case_id} to {self.agency_id}"
