import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.sandbox.demo.seed import demo_data_exists
from apps.sandbox.demo.workez import workez_handoff


class Command(BaseCommand):
    help = "Create the Work-Ez demo owners and write their FMC ids for seed_workez_demo. DEBUG only."

    def add_arguments(self, parser):
        parser.add_argument("--output", default=str(Path(settings.BASE_DIR) / "workez_demo.json"))

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("export_workez_demo only runs with DEBUG=True.")
        if not demo_data_exists():
            raise CommandError("Run seed_demo first.")
        handoff = workez_handoff()
        Path(options["output"]).write_text(json.dumps(handoff, indent=2))
        self.stdout.write(f"Wrote {options['output']} with {len(handoff['owners'])} Work-Ez owners.")
