from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.cases.models import Case
from apps.cases.selectors.timeline import build_timeline


class Command(BaseCommand):
    help = "Print a case timeline in the same order as the console case page. DEBUG only."

    def add_arguments(self, parser):
        parser.add_argument("number")
        parser.add_argument("--from-creation", action="store_true")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("demo_case only runs with DEBUG=True.")
        case = (
            Case.objects.select_related("complainant", "respondent").filter(number=options["number"]).first()
        )
        if case is None:
            raise CommandError("No case with that number.")
        self.stdout.write(f"{case.number}  {case.kind}  {case.status}  {case.outcome or 'undecided'}")
        self.stdout.write(f"Complainant: {case.complainant}  Respondent: {case.respondent or 'unknown'}")
        timeline = build_timeline(case, {"from_creation": options["from_creation"]})
        for item in timeline:
            marker = "  (after snapshot)" if item.after_snapshot else ""
            self.stdout.write(
                f"{item.local_time:<22} {item.source:<14} {item.actor:<24} {item.description}{marker}"
            )
