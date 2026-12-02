from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.ranking.config import load_config
from apps.sandbox.demo import ranking_table


class Command(BaseCommand):
    help = "Print the ranked applicants of a project as a plain table. DEBUG only."

    def add_arguments(self, parser):
        parser.add_argument("project_slug")
        parser.add_argument("--no-rising", action="store_true")
        parser.add_argument("--strict", action="store_true")
        parser.add_argument("--explain")
        parser.add_argument("--page", type=int, default=1)

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("demo_ranking only runs with DEBUG=True.")
        project = ranking_table.find_project(options["project_slug"])
        if project is None:
            raise CommandError("Project not found.")
        if options["explain"]:
            self.write_lines(ranking_table.explain_lines(project, options["explain"]))
            return
        rows = ranking_table.memory_rows(project, options["strict"])
        rising = not options["no_rising"] and project.rising_talent_enabled
        if options["strict"] or options["no_rising"]:
            share = load_config(project.project_type_id)["params"]["rising_share"]
            page_rows = ranking_table.merge_page(rows, options["page"], rising, share)
        else:
            page_rows = ranking_table.stored_rows(project, options["page"], rising)
        start = (options["page"] - 1) * ranking_table.PAGE_SIZE
        lines = [ranking_table.HEADER]
        lines += [ranking_table.format_row(start + index + 1, row) for index, row in enumerate(page_rows)]
        self.write_lines(lines + ranking_table.not_eligible_lines(rows))

    def write_lines(self, lines):
        for line in lines:
            self.stdout.write(line)
