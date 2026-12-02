from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.users.models import Account


class Command(BaseCommand):
    help = "Create a TOTP device for a staff account and print its setup URL."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, **options):
        account = Account.objects.filter(email=options["email"].lower(), is_staff=True).first()
        if account is None:
            raise CommandError("No staff account with that email.")
        device = TOTPDevice.objects.create(user=account, name="default", confirmed=True)
        self.stdout.write(device.config_url)
