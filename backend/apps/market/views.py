from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.module_loading import import_string
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.permissions import HasActivePlan
from apps.core.pagination import StandardPagination
from apps.market import selectors, services
from apps.market.models import ProfileSkill, SavedSearch
from apps.market.serializers import (
    ProfileSkillSerializer,
    ProjectDetailSerializer,
    ProjectWriteSerializer,
    SavedSearchSerializer,
)


def paginated(request, view, items, context):
    paginator = StandardPagination()
    page = paginator.paginate_queryset(items, request, view=view)
    return paginator.get_paginated_response(ProjectDetailSerializer(page, many=True, context=context).data)


def feed_items(request):
    profile = request.user.profile
    if request.query_params.get("recommended") == "true":
        return import_string(settings.RECOMMENDED_FEED_SOURCE)(profile)
    project_filter = selectors.filtered_feed(profile, request.query_params)
    if not project_filter.is_valid():
        raise ValidationError(project_filter.errors)
    projects = project_filter.qs
    point = project_filter.near_point()
    if point is not None:
        return selectors.projects_within(projects, point[0], point[1], project_filter.radius())
    return projects


class ProjectListView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        return paginated(request, self, feed_items(request), {"viewer": request.user.profile})

    def post(self, request):
        serializer = ProjectWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = services.create_project(
            request.user.profile, serializer.validated_data, serializer.requirements() or []
        )
        body = ProjectDetailSerializer(project, context={"viewer": request.user.profile}).data
        return Response(body, status=status.HTTP_201_CREATED)


class MyProjectsView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        projects = selectors.projects_of(request.user.profile)
        return paginated(request, self, projects, {"viewer": request.user.profile})


class ProjectDetailView(APIView):
    permission_classes = [HasActivePlan]

    def get_project(self, request, pk):
        project = selectors.visible_project(request.user.profile, pk)
        if project is None:
            raise Http404
        return project

    def get_own_project(self, request, pk):
        project = self.get_project(request, pk)
        if project.owner_id != request.user.profile.pk:
            raise Http404
        return project

    def get(self, request, pk):
        project = self.get_project(request, pk)
        return Response(ProjectDetailSerializer(project, context={"viewer": request.user.profile}).data)

    def patch(self, request, pk):
        project = self.get_own_project(request, pk)
        serializer = ProjectWriteSerializer(project, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        project = services.update_project(project, serializer.validated_data, serializer.requirements())
        return Response(ProjectDetailSerializer(project, context={"viewer": request.user.profile}).data)

    def delete(self, request, pk):
        services.delete_project(self.get_own_project(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class LookupView(APIView):
    model = None

    def get(self, request):
        return Response(selectors.lookup(self.model))


class MySkillListView(APIView):
    def get(self, request):
        own = ProfileSkill.objects.filter(profile=request.user.profile).select_related("skill").order_by("id")
        return Response(ProfileSkillSerializer(own, many=True).data)

    def post(self, request):
        serializer = ProfileSkillSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile_skill = services.save_profile_skill(request.user.profile, serializer.validated_data)
        return Response(ProfileSkillSerializer(profile_skill).data, status=status.HTTP_201_CREATED)


class MySkillDetailView(APIView):
    def get_own(self, request, pk):
        return get_object_or_404(ProfileSkill.objects.filter(profile=request.user.profile), pk=pk)

    def patch(self, request, pk):
        profile_skill = self.get_own(request, pk)
        serializer = ProfileSkillSerializer(profile_skill, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = {
            "years_experience": serializer.validated_data.get(
                "years_experience", profile_skill.years_experience
            )
        }
        profile_skill = services.save_profile_skill(request.user.profile, data, profile_skill)
        return Response(ProfileSkillSerializer(profile_skill).data)

    def delete(self, request, pk):
        services.delete_profile_skill(self.get_own(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class SavedSearchListView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        own = SavedSearch.objects.filter(profile=request.user.profile).order_by("-created_at")
        return Response(SavedSearchSerializer(own, many=True).data)

    def post(self, request):
        serializer = SavedSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        search = services.save_saved_search(request.user.profile, serializer.validated_data)
        return Response(SavedSearchSerializer(search).data, status=status.HTTP_201_CREATED)


class SavedSearchDetailView(APIView):
    permission_classes = [HasActivePlan]

    def get_own(self, request, pk):
        return get_object_or_404(SavedSearch.objects.filter(profile=request.user.profile), pk=pk)

    def patch(self, request, pk):
        search = self.get_own(request, pk)
        serializer = SavedSearchSerializer(search, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return Response(
            SavedSearchSerializer(
                services.save_saved_search(request.user.profile, serializer.validated_data, search)
            ).data
        )

    def delete(self, request, pk):
        self.get_own(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
