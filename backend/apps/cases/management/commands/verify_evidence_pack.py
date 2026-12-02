from django.core.management.base import BaseCommand, CommandError

from apps.cases.pack import verify_evidence_pack


class Command(BaseCommand):
    help = "Check an evidence pack's manifest signature and file hashes."

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, *args, **options):
        try:
            with open(options["path"], "rb") as archive:
                problems = verify_evidence_pack(archive)
        except OSError as error:
            raise CommandError(f"Cannot open {options['path']}: {error.strerror}") from error
        if problems:
            raise CommandError("Evidence pack failed verification:\n" + "\n".join(problems))
        self.stdout.write(self.style.SUCCESS("Evidence pack verified: signature and every file hash match."))
