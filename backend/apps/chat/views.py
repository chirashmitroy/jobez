from django.http import Http404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.permissions import HasActivePlan
from apps.chat import selectors, services
from apps.chat.serializers import (
    ConversationItemSerializer,
    GroupCreateSerializer,
    MessageCreateSerializer,
    MessageSerializer,
)
from apps.core.downloads import private_file_response
from apps.core.pagination import FeedCursorPagination, StandardPagination
from apps.core.scanning import require_clean
from apps.core.throttles import MessageThrottle
from apps.interactions.selectors import party_application


def member_or_404(request, conversation_id):
    member = selectors.membership(conversation_id, request.user.profile)
    if member is None:
        raise Http404
    return member


class ApplicationChatView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        application = party_application(request.user.profile, pk)
        if application is None:
            raise Http404
        conversation, created = services.open_direct_chat(application, request.user.profile)
        code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response({"conversation_id": conversation.pk}, status=code)


class ConversationListView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.memberships_of(request.user.profile), request, view=self)
        return paginator.get_paginated_response(ConversationItemSerializer(page, many=True).data)

    def post(self, request):
        serializer = GroupCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        conversation = services.create_group(request.user.profile, data["name"], data["member_ids"])
        return Response({"conversation_id": conversation.pk}, status=status.HTTP_201_CREATED)


class MessageListView(APIView):
    permission_classes = [HasActivePlan]

    def get_throttles(self):
        return [MessageThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request, pk):
        member_or_404(request, pk)
        paginator = FeedCursorPagination()
        page = paginator.paginate_queryset(selectors.visible_messages(pk), request, view=self)
        return paginator.get_paginated_response(MessageSerializer(page, many=True).data)

    def post(self, request, pk):
        member = member_or_404(request, pk)
        serializer = MessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        message = services.send_message(
            member.conversation, request.user.profile, data["body"], data.get("attachment")
        )
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


class ConversationReadView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        member = member_or_404(request, pk)
        services.mark_conversation_read(member.conversation, request.user.profile)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MessageAttachmentView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request, pk):
        message = selectors.message_for_member(pk, request.user.profile)
        if message is None:
            raise Http404
        require_clean(message.scan_status)
        return private_file_response(
            message.attachment, message.attachment_name or f"attachment-{message.pk}"
        )
