from django import forms

from apps.cases.models import Case, CybercellAgency
from apps.privacy.models import DataRequest
from apps.privacy.services.access import REASON_CODES
from apps.trust.services.moderation import ACTIONS

DECISION_OUTCOMES = [
    "FAVOUR_COMPLAINANT",
    "FAVOUR_RESPONDENT",
    "SPLIT",
    "NO_FAULT",
    "FRAUD_CONFIRMED",
    "NOT_FRAUD",
]


class ReasonForm(forms.Form):
    reason = forms.CharField(max_length=300, widget=forms.Textarea(attrs={"rows": 3}))


class ConfirmForm(forms.Form):
    confirm = forms.BooleanField(label="I have checked the details above")


class AccessReasonForm(forms.Form):
    reason_code = forms.ChoiceField(choices=[(code, code.replace("_", " ").title()) for code in REASON_CODES])
    reason_text = forms.CharField(max_length=300, required=False)


class ExtendPlanForm(forms.Form):
    days = forms.IntegerField(min_value=1, max_value=90)
    reason = forms.CharField(max_length=300)


class DecideForm(forms.Form):
    outcome = forms.ChoiceField(choices=[(value, value) for value in DECISION_OUTCOMES])
    reason = forms.CharField(max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))
    fraud_suspected = forms.BooleanField(required=False)


class AssessForm(forms.Form):
    payment_verified = forms.BooleanField(required=False)
    proposed = forms.ChoiceField(choices=[("CLAIM_APPROVED", "Approve"), ("CLAIM_REJECTED", "Reject")])
    reason = forms.CharField(max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))
    approved_percent = forms.IntegerField(min_value=0, max_value=100, required=False)
    override_reason = forms.CharField(max_length=500, required=False)


class ReferForm(forms.Form):
    agency = forms.ModelChoiceField(queryset=CybercellAgency.objects.filter(is_active=True))
    complaint_number = forms.CharField(max_length=60, required=False)
    fir_number = forms.CharField(max_length=60, required=False)


class NoteForm(forms.Form):
    body = forms.CharField(max_length=5000, widget=forms.Textarea(attrs={"rows": 4}))


class ModerateForm(forms.Form):
    action = forms.ChoiceField(choices=[(action, action.title()) for action in ACTIONS])
    reason = forms.CharField(max_length=300, required=False)


class ResolveRequestForm(forms.Form):
    status = forms.ChoiceField(
        choices=[
            (value, value)
            for value in (
                DataRequest.Status.IN_PROGRESS,
                DataRequest.Status.COMPLETED,
                DataRequest.Status.REJECTED,
            )
        ]
    )
    resolution = forms.CharField(max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))


class CaseFilterForm(forms.Form):
    kind = forms.ChoiceField(choices=[("", "Any kind"), *Case.Kind.choices], required=False)
    status = forms.ChoiceField(choices=[("", "Any status"), *Case.Status.choices], required=False)
