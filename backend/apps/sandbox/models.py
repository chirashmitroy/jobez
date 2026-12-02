from django.db import models


class SandboxOrder(models.Model):
    order_id = models.CharField(max_length=40, unique=True)
    amount = models.PositiveBigIntegerField()
    currency = models.CharField(max_length=3, default="INR")
    receipt = models.CharField(max_length=80)
    status = models.CharField(max_length=20, default="created")
    simulate = models.CharField(max_length=30, default="success")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.order_id


class SandboxPayment(models.Model):
    payment_id = models.CharField(max_length=40, unique=True)
    order = models.ForeignKey(SandboxOrder, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=20)
    status = models.CharField(max_length=20)
    fingerprint = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.payment_id


class SandboxRefund(models.Model):
    refund_id = models.CharField(max_length=40, unique=True)
    payment = models.ForeignKey(SandboxPayment, on_delete=models.CASCADE, related_name="refunds")
    amount = models.PositiveBigIntegerField()
    status = models.CharField(max_length=20, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.refund_id


class SandboxPayout(models.Model):
    payout_id = models.CharField(max_length=40, unique=True)
    amount = models.PositiveBigIntegerField()
    reference = models.CharField(max_length=80)
    beneficiary = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default="processing")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.payout_id


class SandboxDigilockerRequest(models.Model):
    state = models.CharField(max_length=80)
    holder_name = models.CharField(max_length=160)
    redirect_uri = models.CharField(max_length=500)
    code = models.CharField(max_length=60, blank=True, db_index=True)
    bearer = models.CharField(max_length=60, blank=True, db_index=True)
    selected = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"DigiLocker {self.pk}"


class SandboxKycSession(models.Model):
    name = models.CharField(max_length=160)
    return_url = models.CharField(max_length=500)
    outcome = models.CharField(max_length=30, blank=True)
    code = models.CharField(max_length=60, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"KYC {self.pk}"


class SandboxSms(models.Model):
    message_id = models.CharField(max_length=40, unique=True)
    phone = models.CharField(max_length=20, db_index=True)
    text = models.TextField(max_length=1000)
    status = models.CharField(max_length=20, default="sent")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.message_id


class SandboxTest(models.Model):
    provider_ref = models.CharField(max_length=40, unique=True)
    skill = models.CharField(max_length=80)
    candidate = models.CharField(max_length=160)
    violations = models.PositiveSmallIntegerField(default=0)
    score = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=20, default="invited")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.provider_ref


class SandboxWebhookDelivery(models.Model):
    target = models.CharField(max_length=40)
    event = models.CharField(max_length=60)
    event_id = models.CharField(max_length=60)
    body = models.TextField()
    status = models.CharField(max_length=20, default="queued")
    attempts = models.PositiveSmallIntegerField(default=0)
    response_code = models.PositiveSmallIntegerField(null=True, blank=True)
    related = models.CharField(max_length=60, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.event} -> {self.target} [{self.status}]"
