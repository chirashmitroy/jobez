from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from apps.market.models import Project
from apps.sandbox.demo.edge_cases import run_lab
from apps.sandbox.management.commands.seed_demo import IN_PROCESS_PROVIDERS
from config.celery import app as celery_app


class Command(BaseCommand):
    help = "Add the ranking edge-case lab (one small project per rule) and check every result. DEBUG only."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_edge_cases only runs with DEBUG=True.")
        if Project.objects.filter(title__startswith="Lab: ").exists():
            raise CommandError("The edge-case lab already exists. Run `seed_demo --reset` first.")
        celery_app.conf.task_always_eager = True
        celery_app.conf.task_eager_propagates = True
        with override_settings(**IN_PROCESS_PROVIDERS):
            checks = run_lab()
        for check in checks:
            mark = "PASS" if check.passed else "FAIL"
            self.stdout.write(f"{mark}  {check.project:<36} {check.rule}")
            self.stdout.write(f"      expected: {check.expected}  |  got: {check.actual}")
        failed = [check for check in checks if not check.passed]
        if failed:
            raise CommandError(f"{len(failed)} edge-case checks failed.")
        self.stdout.write(f"All {len(checks)} edge-case checks passed.")
