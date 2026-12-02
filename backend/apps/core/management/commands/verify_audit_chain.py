from django.core.management.base import BaseCommand, CommandError

from apps.core.audit import all_streams, verify_chain


class Command(BaseCommand):
    help = "Recompute the audit hash chain and report the first broken link."

    def add_arguments(self, parser):
        parser.add_argument("--stream")

    def handle(self, *args, **options):
        streams = [options["stream"]] if options["stream"] else list(all_streams())
        broken = []
        for stream in streams:
            first_broken = verify_chain(stream)
            if first_broken is None:
                self.stdout.write(f"{stream}: ok")
            else:
                broken.append(stream)
                self.stdout.write(f"{stream}: broken at sequence {first_broken}")
        if broken:
            raise CommandError(f"Broken audit chains: {', '.join(broken)}")
