from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import BaseModel
from apps.market.models import Project
from apps.users.models import Profile


class Application(BaseModel):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        SHORTLISTED = "SHORTLISTED"
        ACCEPTED = "ACCEPTED"
        REJECTED = "REJECTED"

    class Outcome(models.TextChoices):
        NONE = "NONE"
        COMPLETED = "COMPLETED"
        ABANDONED = "ABANDONED"
        CANCELLED_AFTER_ACCEPT = "CANCELLED_AFTER_ACCEPT"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="applications")
    applicant = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="applications")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    cover_note = models.TextField(max_length=5000)
    quoted_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    timeline_days = models.PositiveIntegerField(null=True, blank=True)
    is_hidden = models.BooleanField(default=False)
    decided_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=24, choices=Outcome.choices, default=Outcome.NONE)
    outcome_at = models.DateTimeField(null=True, blank=True)
    delivered_on_time = models.BooleanField(null=True, blank=True)
    payment_status_note = models.TextField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "applicant"], name="application_once")]
        indexes = [
            models.Index(fields=["applicant", "-created_at"], name="application_applicant"),
            models.Index(fields=["project", "status"], name="application_project_status"),
        ]

    def __str__(self):
        return f"{self.applicant_id} -> {self.project_id} [{self.status}]"


class ProjectPass(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="project_passes")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="passes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "project"], name="pass_once")]

    def __str__(self):
        return f"{self.profile_id} passed {self.project_id}"


class Review(BaseModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reviews_written")
    reviewee = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reviews_received")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(max_length=2000, blank=True)
    reviewer_credibility = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "reviewer", "reviewee"], name="review_once"),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_range"
            ),
        ]
        indexes = [models.Index(fields=["reviewee", "-created_at"], name="review_reviewee")]

    def __str__(self):
        return f"{self.rating}* for {self.reviewee_id}"
