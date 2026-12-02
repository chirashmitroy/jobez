from pathlib import Path

import yaml
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

from apps.sandbox.apidocs.openapi import openapi_document
from apps.sandbox.apidocs.run import record_everything
from apps.sandbox.apidocs.writers import endpoints_markdown, examples_json, postman_collection
from apps.sandbox.demo.seed import demo_data_exists
from apps.sandbox.management.commands.seed_demo import IN_PROCESS_PROVIDERS
from config.celery import app as celery_app

DOC_PROVIDERS = {
    **IN_PROCESS_PROVIDERS,
    "KYC_PROVIDER_CLASS": "apps.users.providers.DummyKycProvider",
    "GSTIN_PROVIDER_CLASS": "apps.users.providers.DummyGstinProvider",
}
LOCAL_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


class Command(BaseCommand):
    help = (
        "Call every API endpoint as the demo users and write docs/api. Changes are rolled back. DEBUG only."
    )

    def add_arguments(self, parser):
        parser.add_argument("--out", default=str(Path(settings.BASE_DIR) / "docs" / "api"))

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("export_api_examples only runs with DEBUG=True.")
        if not demo_data_exists():
            raise CommandError("Run `python manage.py seed_demo --with-cases` first.")
        celery_app.conf.task_always_eager = True
        with override_settings(CACHES=LOCAL_CACHE, ALLOWED_HOSTS=["*"], **DOC_PROVIDERS):
            recorder = record_everything()
        out = Path(options["out"])
        out.mkdir(parents=True, exist_ok=True)
        (out / "ENDPOINTS.md").write_text(endpoints_markdown(recorder.calls) + "\n", encoding="utf-8")
        (out / "FindMyCoworker.postman_collection.json").write_text(
            postman_collection(recorder.calls) + "\n", encoding="utf-8"
        )
        (out / "examples.json").write_text(examples_json(recorder.calls) + "\n", encoding="utf-8")
        document = openapi_document(recorder.calls)
        (out / "openapi.yaml").write_text(
            yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
        self.stdout.write(f"Recorded {len(recorder.calls)} calls into {out}")
