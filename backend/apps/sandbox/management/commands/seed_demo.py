from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from apps.sandbox.demo.people import demo_email
from apps.sandbox.demo.seed import DEMO_ROLES, demo_data_exists, reset_demo_data, seed_demo
from apps.sandbox.demo.staff import staff_lines
from config.celery import app as celery_app

IN_PROCESS_PROVIDERS = {
    "SMS_PROVIDER_CLASS": "apps.core.sms.DummySmsProvider",
    "PAYMENT_GATEWAY_CLASS": "apps.billing.gateways.DummyGateway",
    "CREDENTIAL_PROVIDER_CLASS": "apps.verification.providers.DummyCredentialProvider",
    "ASSESSMENT_PROVIDER_CLASS": "apps.verification.providers.DummyAssessmentProvider",
    "PAYOUT_PROVIDER_CLASS": "apps.billing.gateways.DummyPayoutProvider",
    "FILE_SCANNER_CLASS": "apps.core.scanning.DummyFileScanner",
}


class Command(BaseCommand):
    help = "Create deterministic demo data through the real services. DEBUG only."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")
        parser.add_argument("--with-cases", action="store_true")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs with DEBUG=True.")
        if options["reset"]:
            reset_demo_data()
        elif demo_data_exists():
            raise CommandError("Demo data already exists. Run with --reset.")
        celery_app.conf.task_always_eager = True
        celery_app.conf.task_eager_propagates = True
        with override_settings(**IN_PROCESS_PROVIDERS):
            result = seed_demo(with_cases=options["with_cases"])
        self.print_summary(result)
        if result["journeys"]:
            self.print_journeys(result["journeys"])

    def print_summary(self, result):
        self.stdout.write("Demo logins (POST /api/auth/dev-login/ with the email):")
        for key, role in DEMO_ROLES.items():
            self.stdout.write(f"  {demo_email(key):<32} {role}")
        assessment = result["sameer_assessment"]
        score = f"{assessment.score:.0f}" if assessment else "?"
        self.stdout.write(
            f"Sameer's application: refused ({result['sameer_refusal']}), risk score {score}, BLOCK."
        )

    def print_journeys(self, journeys):
        scam = journeys["scam"]
        self.stdout.write(
            f"Scam case {scam['scam'].number}: {scam['scam'].outcome}; Sameer 2 and Sameer 3 banned."
        )
        payout = scam["payout"]
        pack = scam["referral"].pack_sha256[:16]
        self.stdout.write(
            f"Claim {scam['claim'].number}: recommended {scam['assessment'].recommended_percent}%, "
            f"payout Rs {payout.amount} {payout.status}; evidence pack sha256 {pack}..."
        )
        self.stdout.write(f"Dispute {journeys['dispute'].number}: {journeys['dispute'].outcome}.")
        for name, message in journeys["rejected"]["refusals"].items():
            self.stdout.write(f"Refused claim ({name}): {message}")
        privacy = journeys["privacy"]
        self.stdout.write(
            f"Privacy: export {privacy['export'].status}, erasure {privacy['in_grace'].status} (grace), "
            f"erasure {privacy['on_hold'].status} (legal hold)."
        )
        for line in staff_lines(journeys["staff"], scam["referral"].agency.officers.first().account):
            self.stdout.write(line)
