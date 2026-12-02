from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.billing.reports import gst_report_zip


class Command(BaseCommand):
    help = "Write the monthly GST report (B2B and B2C CSVs) as a ZIP file."

    def add_arguments(self, parser):
        parser.add_argument("--month", required=True, help="YYYY-MM")
        parser.add_argument("--output", default="")

    def handle(self, *args, **options):
        try:
            year, month = (int(part) for part in options["month"].split("-"))
            first_day = date(year, month, 1)
        except ValueError as error:
            raise CommandError("Use --month YYYY-MM.") from error
        output = options["output"] or f"gst-{options['month']}.zip"
        with open(output, "wb") as handle:
            handle.write(gst_report_zip(first_day))
        self.stdout.write(f"Wrote {output}")
