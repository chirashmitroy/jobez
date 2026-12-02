from celery.exceptions import TimeoutError as CeleryTimeout
from django.core.management.base import BaseCommand, CommandError

from apps.core.tasks import ping
from config.celery import app

WAIT_SECONDS = 20


class Command(BaseCommand):
    help = "Send one task to every Celery queue and wait for the replies."

    def handle(self, *args, **options):
        failed = []
        for queue in app.conf.task_queues:
            try:
                ping.apply_async(queue=queue.name).get(timeout=WAIT_SECONDS)
                self.stdout.write(f"{queue.name}: ok")
            except CeleryTimeout:
                failed.append(queue.name)
                self.stdout.write(f"{queue.name}: no reply in {WAIT_SECONDS}s")
        if failed:
            raise CommandError(f"Queues without workers: {', '.join(failed)}")
