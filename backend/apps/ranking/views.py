from datetime import timedelta

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.permissions import HasActivePlan
from apps.core.exceptions import LimitReached
from apps.core.pagination import page_number_from
from apps.interactions.models import Application
from apps.market.models import Project
from apps.ranking import selectors, tasks
from apps.ranking.config import load_config
from apps.ranking.serializers import (
    PublicProfileSerializer,
    RankedApplicantSerializer,
    ScoreBreakdownSerializer,
    UnscoredApplicantSerializer,
)
from apps.ranking.services.scores import log_event, log_impressions

STATUS_FILTERS = ("SHORTLISTED", "ACCEPTED", "REJECTED")
RESCORE_INTERVAL = timedelta(hours=1)


def own_project(request, pk):
    return get_object_or_404(Project.objects.filter(owner=request.user.profile), pk=pk)


def conversation_ids(scores) -> dict:
    application_ids = [item.application_id for item in scores]
    rows = Application.objects.filter(pk__in=application_ids, conversations__isnull=False).values_list(
        "pk", "conversations__id"
    )
    return dict(rows)


def ranked_results(request, project, page):
    tab = request.query_params.get("tab", "ranked")
    status_filter = request.query_params.get("status")
    if status_filter in STATUS_FILTERS:
        return "status", selectors.scores_with_status(project, status_filter, page)
    if tab == "not_eligible":
        return tab, selectors.not_eligible_scores(project, page)
    if tab == "scoring":
        return tab, selectors.unscored_applications(project, page)
    rising_share = load_config(project.project_type_id)["params"]["rising_share"]
    return "ranked", selectors.ranked_page(project, page, selectors.PAGE_SIZE, rising_share)


class ApplicantsView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request, pk):
        project = own_project(request, pk)
        page = page_number_from(request)
        tab, items = ranked_results(request, project, page)
        if tab == "scoring":
            return Response(
                {"tab": tab, "page": page, "results": UnscoredApplicantSerializer(items, many=True).data}
            )
        context = {"conversations": conversation_ids(items)}
        if tab == "ranked":
            log_impressions(items, request.user.profile.pk, (page - 1) * selectors.PAGE_SIZE + 1)
        body = {
            "tab": tab,
            "page": page,
            "results": RankedApplicantSerializer(items, many=True, context=context).data,
        }
        return Response(body)


class ScoreBreakdownView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request, pk, application_id):
        project = own_project(request, pk)
        application = get_object_or_404(Application.objects.filter(project=project), pk=application_id)
        breakdown = selectors.score_breakdown(application)
        if breakdown is None:
            raise Http404
        log_event(application, "OPEN", request.user.profile.pk)
        return Response(ScoreBreakdownSerializer(breakdown).data)


class RescoreView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        project = own_project(request, pk)
        now = timezone.now()
        if project.last_rescored_at and project.last_rescored_at > now - RESCORE_INTERVAL:
            raise LimitReached("You can refresh scores once per hour.")
        Project.objects.filter(pk=project.pk).update(last_rescored_at=now)
        tasks.rescore_project_task.delay(project.pk)
        return Response({"status": "scheduled"}, status=status.HTTP_202_ACCEPTED)


class PublicProfileView(APIView):
    def get(self, request, pk):
        data = selectors.public_profile(pk)
        if data is None:
            raise Http404
        return Response(PublicProfileSerializer(data).data)
