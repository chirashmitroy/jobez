from apps.interactions.models import Application


def make_application(project, applicant, status="PENDING", **fields):
    values = {"cover_note": "I have done similar work.", "quoted_amount": "200000.00", "timeline_days": 30}
    values.update(fields)
    return Application.objects.create(project=project, applicant=applicant, status=status, **values)
