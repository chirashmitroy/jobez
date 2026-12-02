from django.core.management.base import BaseCommand

from apps.market.models import Project
from apps.ranking.tasks import rescore_project_task


class Command(BaseCommand):
    help = "Re-score open applications on active projects in chunks on the scoring queue."

    def add_arguments(self, parser):
        parser.add_argument("--project-type", type=int)

    def handle(self, *args, **options):
        projects = Project.objects.filter(status=Project.Status.ACTIVE)
        if options["project_type"]:
            projects = projects.filter(project_type_id=options["project_type"])
        count = 0
        for project_id in projects.values_list("id", flat=True).iterator(chunk_size=2000):
            rescore_project_task.delay(project_id)
            count += 1
        self.stdout.write(f"Scheduled re-scoring for {count} projects.")
