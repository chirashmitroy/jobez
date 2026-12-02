from django.contrib.postgres.indexes import BrinIndex
from django.db import models

from apps.core.models import BaseModel
from apps.interactions.models import Application
from apps.market.models import Project, ProjectType
from apps.users.models import Profile


class RankingConfig(BaseModel):
    project_type = models.ForeignKey(
        ProjectType, null=True, blank=True, on_delete=models.CASCADE, related_name="ranking_configs"
    )
    version = models.PositiveIntegerField(default=1)
    weights = models.JSONField(default=dict)
    params = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project_type"],
                condition=models.Q(is_active=True),
                name="ranking_one_active_config",
                nulls_distinct=False,
            )
        ]

    def __str__(self):
        scope = self.project_type or "global"
        return f"Ranking config {scope} v{self.version}"


class ProfileStats(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="ranking_stats")
    weighted_rating_sum = models.FloatField(default=0)
    weighted_rating_count = models.FloatField(default=0)
    review_count = models.PositiveIntegerField(default=0)
    completed_count = models.PositiveIntegerField(default=0)
    abandoned_count = models.PositiveIntegerField(default=0)
    cancelled_after_accept_count = models.PositiveIntegerField(default=0)
    timed_count = models.PositiveIntegerField(default=0)
    on_time_count = models.PositiveIntegerField(default=0)
    industry_counts = models.JSONField(default=dict)
    type_counts = models.JSONField(default=dict)
    avg_reply_minutes = models.FloatField(null=True, blank=True)
    active_engagements = models.PositiveIntegerField(default=0)
    recent_wins_7d = models.PositiveIntegerField(default=0)
    penalty_points = models.FloatField(default=0)
    credibility = models.FloatField(default=0.2)
    ring_flagged = models.BooleanField(default=False)
    recomputed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "profile stats"

    def __str__(self):
        return f"Stats for {self.profile_id}"


class PenaltyEvent(models.Model):
    class Kind(models.TextChoices):
        LOST_DISPUTE = "LOST_DISPUTE"
        FRAUD_CLAIM = "FRAUD_CLAIM"

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="penalty_events")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    reference = models.CharField(max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "kind", "reference"], name="penalty_once")]

    def __str__(self):
        return f"{self.kind} for {self.profile_id}"


class ApplicationScore(models.Model):
    application = models.OneToOneField(Application, on_delete=models.CASCADE, related_name="score")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+", db_index=False)
    eligible = models.BooleanField(default=False)
    ineligible_reason = models.CharField(max_length=80, blank=True)
    is_open = models.BooleanField(default=True)
    is_rising = models.BooleanField(default=False)
    fit = models.FloatField(default=0)
    reputation = models.FloatField(default=0)
    proximity = models.FloatField(default=0)
    verification = models.FloatField(default=0)
    proposal = models.FloatField(default=0)
    responsiveness = models.FloatField(default=0)
    bonus = models.FloatField(default=0)
    penalty = models.FloatField(default=0)
    dampener = models.FloatField(default=0)
    final_score = models.FloatField(default=0)
    distance_km = models.FloatField(null=True, blank=True)
    reasons = models.JSONField(default=list)
    config_version = models.PositiveIntegerField(default=1)
    scored_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(
                fields=["project", "-final_score", "id"],
                condition=models.Q(eligible=True, is_open=True, is_rising=False),
                name="rank_main",
            ),
            models.Index(
                fields=["project", "-final_score", "id"],
                condition=models.Q(eligible=True, is_open=True, is_rising=True),
                name="rank_rising",
            ),
            models.Index(fields=["project", "eligible"], name="rank_eligible"),
        ]

    def __str__(self):
        return f"{self.application_id}: {self.final_score}"


class RankingEvent(models.Model):
    class Kind(models.TextChoices):
        IMPRESSION = "IMPRESSION"
        OPEN = "OPEN"
        SHORTLIST = "SHORTLIST"
        ACCEPT = "ACCEPT"
        REJECT = "REJECT"
        OUTCOME_COMPLETED = "OUTCOME_COMPLETED"
        OUTCOME_ABANDONED = "OUTCOME_ABANDONED"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+", db_index=False)
    viewer = models.ForeignKey(
        Profile, null=True, on_delete=models.SET_NULL, related_name="+", db_index=False
    )
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="+", db_index=False)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    position = models.PositiveIntegerField(null=True, blank=True)
    final_score = models.FloatField(null=True, blank=True)
    config_version = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [BrinIndex(fields=["created_at"], name="ranking_event_brin")]

    def __str__(self):
        return f"{self.kind} {self.application_id}"
