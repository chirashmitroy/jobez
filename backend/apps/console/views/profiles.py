from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.billing.models import Subscription
from apps.billing.selectors import active_subscription, plan_status
from apps.billing.services.lifecycle import extend_plan
from apps.cases.models import Case
from apps.cases.services.linked import linked_accounts
from apps.chat.models import Message
from apps.console import forms
from apps.console.permissions import can_view_case
from apps.console.views.base import ROW_LIMIT, ActionView, ConsoleView, TableView, cell_link
from apps.core.exceptions import RuleBroken
from apps.interactions.models import Application
from apps.market.models import Project
from apps.notifications.models import Notification
from apps.privacy.models import LegalHold
from apps.privacy.services.access import record_data_access
from apps.privacy.services.consent import consent_state
from apps.privacy.services.holds import place_hold
from apps.ranking.models import ProfileStats
from apps.trust.models import Strike
from apps.trust.services.strikes import issue_strike, lift_strikes
from apps.users.models import Profile
from apps.verification.models import Credential


def search_profiles(query: str):
    profiles = Profile.objects.select_related("account").order_by("-created_at")
    if not query:
        return profiles.none()
    match = (
        Q(first_name__icontains=query)
        | Q(last_name__icontains=query)
        | Q(account__email__iexact=query)
        | Q(phone=query)
        | Q(gstin__iexact=query)
    )
    if query.isdigit():
        match |= Q(pk=int(query))
    return profiles.filter(match)


class ProfileSearchView(TableView):
    page = "profiles"
    title = "Profiles"
    columns = ["Profile", "Email", "Phone", "Standing", "KYC"]
    template_name = "console/search.html"

    def rows(self):
        return [
            {
                "cells": [
                    cell_link(
                        profile.full_name or profile.pk,
                        reverse("admin:console_profile_360", args=[profile.pk]),
                    ),
                    profile.account.email,
                    profile.phone,
                    profile.standing,
                    profile.kyc_status,
                ]
            }
            for profile in search_profiles(self.request.GET.get("q", "").strip()[:100])[:ROW_LIMIT]
        ]


def profile_360_data(profile: Profile) -> dict:
    return {
        "profile": profile,
        "consents": consent_state(profile),
        "plans": Subscription.objects.filter(profile=profile).select_related("plan").order_by("-starts_at"),
        "strikes": Strike.objects.filter(profile=profile).order_by("-created_at"),
        "stats": ProfileStats.objects.filter(profile=profile).first(),
        "credentials": Credential.objects.filter(profile=profile).order_by("-created_at"),
        "linked": linked_accounts([profile]),
        "projects": Project.objects.filter(owner=profile).order_by("-created_at")[:50],
        "applications": Application.objects.filter(applicant=profile)
        .select_related("project")
        .order_by("-created_at")[:50],
        "cases": Case.objects.filter(Q(complainant=profile) | Q(respondent=profile)).order_by("-created_at"),
        "notifications": Notification.objects.filter(recipient=profile).order_by("-created_at")[:30],
        "holds": LegalHold.objects.filter(profile=profile, released_at__isnull=True),
    }


class Profile360View(ConsoleView):
    page = "profile_360"
    title = "Profile 360"
    template_name = "console/profile_360.html"

    def profile(self):
        return get_object_or_404(Profile.objects.select_related("account"), pk=self.kwargs["pk"])

    def case_in_scope(self):
        case_id = self.request.GET.get("case", "")
        case = Case.objects.filter(pk=int(case_id)).first() if case_id.isdigit() else None
        return case if case and can_view_case(self.request.user, case, self.ip()) else None

    def show(self, profile, case=None, reason_code="", reason_text=""):
        record_data_access(
            self.request.user, profile, "profile_360", self.ip(), case, reason_code, reason_text
        )
        return self.render(profile_360_data(profile))

    def get(self, request, pk):
        profile = self.profile()
        case = self.case_in_scope()
        if case is not None:
            return self.show(profile, case)
        return self.render(
            {"form": forms.AccessReasonForm(), "summary": f"Open the full profile of #{profile.pk}?"},
            "console/form.html",
        )

    def post(self, request, pk):
        profile = self.profile()
        form = forms.AccessReasonForm(request.POST)
        if form.is_valid():
            try:
                return self.show(
                    profile, None, form.cleaned_data["reason_code"], form.cleaned_data["reason_text"]
                )
            except RuleBroken as error:
                form.add_error(None, error.message)
        return self.render(
            {"form": form, "summary": f"Open the full profile of #{profile.pk}?"}, "console/form.html"
        )


class ProfileSummaryView(ConsoleView):
    page = "profile_summary"
    title = "Profile summary"
    template_name = "console/profile_summary.html"

    def get(self, request, pk):
        profile = get_object_or_404(Profile.objects.select_related("account"), pk=pk)
        record_data_access(request.user, profile, "profile_summary", self.ip(), None, "SUPPORT_TICKET")
        return self.render(
            {
                "profile": profile,
                "plan": plan_status(profile),
                "messages_sent": Message.objects.filter(sender=profile).count(),
            }
        )


class ProfileActionView(ActionView):
    title = "Confirm profile action"
    page = "dashboard"
    form_class = forms.ReasonForm
    descriptions = {
        "restrict": "Issue the next strike on the ladder. The person is notified.",
        "ban": "Ban the account for confirmed fraud. Sign-in stops and content is hidden.",
        "lift": "Lift every active strike and restore normal standing.",
        "hold": "Place a legal hold. Erasure and retention will skip this profile.",
    }

    def target(self):
        return get_object_or_404(Profile.objects.select_related("account"), pk=self.kwargs["pk"])

    def describe(self, profile):
        return f"{self.descriptions[self.action]} Profile: {profile.full_name} (#{profile.pk})."

    def perform(self, profile, data):
        staff = self.request.user
        if self.action == "restrict":
            issue_strike(profile, data["reason"], None, staff)
        elif self.action == "ban":
            issue_strike(profile, data["reason"], None, staff, confirmed_scam=True)
        elif self.action == "lift":
            lift_strikes(profile, staff, data["reason"])
        else:
            place_hold(profile, data["reason"], staff)

    def done_url(self, profile):
        return reverse("admin:console_profiles") + f"?q={profile.pk}"


class ExtendPlanView(ProfileActionView):
    action = "extend_plan"
    form_class = forms.ExtendPlanForm

    def describe(self, profile):
        subscription = active_subscription(profile)
        plan = (
            f"{subscription.plan.display_name} until {subscription.ends_at:%d %b %Y}"
            if subscription
            else "no plan"
        )
        return f"Extend the current plan of {profile.full_name} (#{profile.pk}). Now: {plan}."

    def perform(self, profile, data):
        subscription = active_subscription(profile)
        if subscription is None:
            raise RuleBroken("This profile has no active plan to extend.")
        extend_plan(subscription, data["days"], data["reason"], self.request.user)
