from django.core.management.base import BaseCommand, CommandError

from apps.core.audit import append_audit
from apps.users.models import Account
from apps.users.services.tokens import revoke_all_tokens


class Command(BaseCommand):
    help = "Blacklist outstanding refresh tokens for every account, or for one profile."

    def add_arguments(self, parser):
        parser.add_argument("--profile", type=int)

    def handle(self, *args, **options):
        accounts = Account.objects.all()
        if options["profile"]:
            accounts = accounts.filter(profile__pk=options["profile"])
            if not accounts.exists():
                raise CommandError("No profile with that id.")
        revoked = sum(revoke_all_tokens(account) for account in accounts.iterator())
        append_audit(
            "staff", None, "sessions.revoked", None, {"profile": options["profile"], "tokens": revoked}
        )
        self.stdout.write(f"Revoked {revoked} refresh tokens.")
