from django.core.management.base import BaseCommand

from apps.privacy.retention import apply_retention


class Command(BaseCommand):
    help = "Apply the data retention rules. Held profiles are skipped."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        for run in apply_retention(dry_run=options["dry_run"]):
            label = "would affect" if run.dry_run else "affected"
            self.stdout.write(f"{run.rule.key}: {label} {run.affected} rows in {run.duration_ms} ms")
