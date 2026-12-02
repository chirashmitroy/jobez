import pytest
from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.chat.models import Conversation, ConversationMember, Message, ReplyTiming
from apps.chat.services import open_direct_chat, send_message
from apps.interactions.tests.factories import make_application
from apps.market.tests.factories import make_project
from apps.notifications.models import Notification
from apps.ranking.models import ProfileStats
from apps.users.services.tokens import issue_tokens
from config.asgi import application as asgi_application
from conftest import give_consent, make_member

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


@pytest.fixture
def owner():
    return make_member(first_name="Omkar")


@pytest.fixture
def worker():
    return make_member(first_name="Neha")


@pytest.fixture
def application(owner, worker):
    return make_application(make_project(owner), worker)


@pytest.fixture
def conversation(application, owner):
    return open_direct_chat(application, owner)[0]


@pytest.mark.django_db
def test_direct_chat_opens_once(client_for, owner, worker, application):
    first = client_for(owner).post(f"/api/applications/{application.pk}/chat/")
    second = client_for(worker).post(f"/api/applications/{application.pk}/chat/")

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json() == second.json()
    assert Conversation.objects.get().direct_key == ":".join(map(str, sorted([owner.pk, worker.pk])))


@pytest.mark.django_db
def test_stranger_cannot_open_chat(client_for, application):
    assert client_for(make_member()).post(f"/api/applications/{application.pk}/chat/").status_code == 404


@pytest.mark.django_db
def test_send_updates_unread_and_read_clears(client_for, owner, worker, conversation):
    response = client_for(owner).post(
        f"/api/conversations/{conversation.pk}/messages/", {"body": "Hello Neha"}
    )

    assert response.status_code == 201
    member = ConversationMember.objects.get(conversation=conversation, profile=worker)
    assert member.unread_count == 1
    client_for(worker).post(f"/api/conversations/{conversation.pk}/read/")
    member.refresh_from_db()
    assert member.unread_count == 0


@pytest.mark.django_db
def test_non_member_gets_404(client_for, conversation):
    stranger = client_for(make_member())

    assert stranger.get(f"/api/conversations/{conversation.pk}/messages/").status_code == 404
    assert stranger.post(f"/api/conversations/{conversation.pk}/messages/", {"body": "hi"}).status_code == 404


@pytest.mark.django_db
def test_warn_message_sets_safety_banner(client_for, owner, conversation):
    client_for(owner).post(
        f"/api/conversations/{conversation.pk}/messages/", {"body": "Pay the advance payment first"}
    )

    item = client_for(owner).get("/api/conversations/").json()["results"][0]

    assert Message.objects.get().risk_decision == "WARN"
    assert "Never pay outside agreed terms" in item["safety_warning"]


@pytest.mark.django_db
def test_blocked_message_is_stored_hidden_and_not_delivered(client_for, owner, worker, conversation):
    body = "Registration fee and security deposit, pay first on whatsapp 98765 43210"

    response = client_for(owner).post(f"/api/conversations/{conversation.pk}/messages/", {"body": body})

    assert response.status_code == 400
    blocked = Message.objects.get()
    assert (blocked.risk_decision, blocked.is_hidden) == ("BLOCK", True)
    assert client_for(worker).get(f"/api/conversations/{conversation.pk}/messages/").json()["results"] == []
    assert ConversationMember.objects.get(conversation=conversation, profile=worker).unread_count == 0


@pytest.mark.django_db
def test_contact_details_allowed_after_acceptance(owner, worker, application, conversation):
    application.status = "ACCEPTED"
    application.save()

    message = send_message(conversation, owner, "Call me on 98765 43210 to plan the site visit")

    assert message.risk_decision == "ALLOW"


@pytest.mark.django_db
def test_attachment_download_members_only(
    client_for, owner, worker, conversation, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        client_for(owner).post(
            f"/api/conversations/{conversation.pk}/messages/",
            {"body": "", "attachment": SimpleUploadedFile("plan.pdf", PDF)},
            format="multipart",
        )
    message = Message.objects.get()
    assert message.scan_status == "CLEAN"

    member_download = client_for(worker).get(f"/api/messages/{message.pk}/attachment/")
    stranger_download = client_for(make_member()).get(f"/api/messages/{message.pk}/attachment/")

    assert member_download.status_code == 200
    assert member_download["Content-Disposition"].startswith("attachment")
    assert stranger_download.status_code == 404


@pytest.mark.django_db
def test_wrong_attachment_type_rejected(client_for, owner, conversation):
    response = client_for(owner).post(
        f"/api/conversations/{conversation.pk}/messages/",
        {"attachment": SimpleUploadedFile("plan.pdf", b"MZ not a pdf")},
        format="multipart",
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_group_needs_existing_direct_chats(client_for, owner, worker, conversation):
    stranger = make_member()
    client = client_for(owner)

    refused = client.post(
        "/api/conversations/", {"name": "Team", "member_ids": [worker.pk, stranger.pk]}, format="json"
    )
    created = client.post("/api/conversations/", {"name": "Team", "member_ids": [worker.pk]}, format="json")

    assert refused.json() == {"detail": "You can only add people you already chat with."}
    assert created.status_code == 201


@pytest.mark.django_db
def test_reply_timing_feeds_stats(owner, worker, conversation, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        send_message(conversation, owner, "Hello")
    with django_capture_on_commit_callbacks(execute=True):
        send_message(conversation, worker, "Hi, available tomorrow")

    assert ReplyTiming.objects.filter(profile=worker).count() == 1
    assert ProfileStats.objects.get(profile=worker).avg_reply_minutes is not None


@pytest.mark.django_db
def test_query_budgets(client_for, owner, worker, conversation, django_assert_max_num_queries):
    for index in range(30):
        send_message(conversation, owner, f"Update {index}")
    client = client_for(worker)
    client.get("/api/conversations/")

    with django_assert_max_num_queries(5):
        client.get("/api/conversations/")
    with django_assert_max_num_queries(4):
        response = client.get(f"/api/conversations/{conversation.pk}/messages/")

    assert len(response.json()["results"]) == 20


@pytest.mark.django_db
def test_ban_hides_messages_and_warns(owner, worker, conversation, django_capture_on_commit_callbacks):
    from apps.core.signals import profile_banned

    send_message(conversation, owner, "Hello")
    with django_capture_on_commit_callbacks(execute=True):
        profile_banned.send(sender=None, profile=owner)

    assert Message.objects.get().is_hidden
    assert Notification.objects.filter(recipient=worker, template_key="trust.ban_cascade").count() == 1


def socket_for(profile):
    give_consent(profile)
    token = str(issue_tokens(profile.account).access_token)
    headers = [(b"origin", b"http://testserver"), (b"cookie", f"access={token}".encode())]
    return WebsocketCommunicator(asgi_application, "/ws/", headers=headers)


@pytest.mark.django_db(transaction=True)
def test_two_sockets_exchange_a_message():
    owner = make_member(first_name="Omkar")
    worker = make_member(first_name="Neha")
    conversation = open_direct_chat(make_application(make_project(owner), worker), owner)[0]
    owner_socket = socket_for(owner)
    worker_socket = socket_for(worker)

    async def exchange():
        await owner_socket.connect()
        await worker_socket.connect()
        await database_sync_to_async(send_message)(conversation, owner, "Site visit at 10?")
        received = await worker_socket.receive_json_from(timeout=2)
        unread = await worker_socket.receive_json_from(timeout=2)
        echoed = await owner_socket.receive_json_from(timeout=2)
        await owner_socket.disconnect()
        await worker_socket.disconnect()
        return received, unread, echoed

    received, unread, echoed = async_to_sync(exchange)()

    assert received["type"] == "message"
    assert received["payload"]["body"] == "Site visit at 10?"
    assert unread == {
        "type": "conversation",
        "payload": {"conversation_id": conversation.pk, "unread_count": 1},
    }
    assert echoed["payload"]["sender_id"] == owner.pk
