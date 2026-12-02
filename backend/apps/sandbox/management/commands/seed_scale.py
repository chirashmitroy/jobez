import time

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError

from apps.ranking.selectors import open_eligible_scores, ranked_page
from apps.ranking.services.scores import rising_count_key
from apps.sandbox.demo.scale import seed_scale


class Command(BaseCommand):
    help = "Create a synthetic project with many scored applicants and time the ranked page. DEBUG only."

    def add_arguments(self, parser):
        parser.add_argument("--applicants", type=int, default=1_000_000)
        parser.add_argument("--batch", type=int, default=5000)

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_scale only runs with DEBUG=True.")
        project = seed_scale(options["applicants"], options["batch"], self.stdout.write)
        self.stdout.write("Synthetic ProfileStats values are random, not built from history rows.")
        cache.delete(rising_count_key(project.pk))
        for page in (1, 10, 500):
            started = time.monotonic()
            items = ranked_page(project, page, 20, 0.2)
            elapsed = (time.monotonic() - started) * 1000
            self.stdout.write(f"ranked_page page {page}: {len(items)} items in {elapsed:.1f} ms")
        plan = open_eligible_scores(project).filter(is_rising=False).order_by("-final_score", "id")[:20]
        self.stdout.write(plan.explain(analyze=True))
