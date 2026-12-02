from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.permissions import HasActivePlan
from apps.core.pagination import StandardPagination
from apps.core.throttles import ApplyThrottle
from apps.interactions import selectors, services
from apps.interactions.serializers import (
    ApplySerializer,
    CompleteSerializer,
    DecisionSerializer,
    MyApplicationSerializer,
    PaymentNoteSerializer,
    ReviewCreateSerializer,
    ReviewSerializer,
)
from apps.market.models import Project
from apps.market.selectors import visible_project
from apps.users.models import Profile


def project_for(request, pk):
    project = visible_project(request.user.profile, pk)
    if project is None:
        raise Http404
    return project


def own_project(request, pk):
    return get_object_or_404(Project.objects.filter(owner=request.user.profile), pk=pk)


class ApplyView(APIView):
    permission_classes = [HasActivePlan]
    throttle_classes = [ApplyThrottle]

    def post(self, request, pk):
        project = project_for(request, pk)
        serializer = ApplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = services.apply_to_project(request.user.profile, project, serializer.validated_data)
        return Response(MyApplicationSerializer(application).data, status=status.HTTP_201_CREATED)


class PassView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        services.pass_project(request.user.profile, project_for(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class MyApplicationsView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        paginator = StandardPagination()
        page = paginator.paginate_queryset(
            selectors.applications_of(request.user.profile), request, view=self
        )
        return paginator.get_paginated_response(MyApplicationSerializer(page, many=True).data)


class ApplicationDecisionView(APIView):
    permission_classes = [HasActivePlan]

    def patch(self, request, pk):
        application = selectors.owned_application(request.user.profile, pk)
        if application is None:
            raise Http404
        serializer = DecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = services.decide_application(
            application, serializer.validated_data["status"], request.user.profile
        )
        return Response({"id": application.pk, "status": application.status})


class PaymentNoteView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        application = selectors.party_application(request.user.profile, pk)
        if application is None:
            raise Http404
        serializer = PaymentNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.record_payment_note(application, serializer.validated_data["note"], request.user.profile)
        return Response({"payment_status_note": application.payment_status_note})


class CompleteProjectView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        project = own_project(request, pk)
        serializer = CompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = services.complete_project(
            project, request.user.profile, serializer.validated_data["outcomes"]
        )
        return Response({"id": project.pk, "status": project.status})


class ReviewCreateView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        serializer = ReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        review = services.create_review(
            project, request.user.profile, data["reviewee"], data["rating"], data["comment"]
        )
        return Response(ReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class ProfileReviewsView(APIView):
    def get(self, request, pk):
        reviewee = get_object_or_404(Profile.objects.filter(account__is_active=True), pk=pk)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.reviews_of(reviewee), request, view=self)
        return paginator.get_paginated_response(ReviewSerializer(page, many=True).data)
