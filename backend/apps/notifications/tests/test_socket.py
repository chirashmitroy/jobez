import pytest
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator

from apps.notifications.services import notify
from apps.users.services.tokens import issue_tokens
from apps.users.tests.factories import make_profile
from config.asgi import application
from conftest import give_consent


def socket_for(profile, origin=b"http://testserver"):
    headers = [(b"origin", origin)]
    if profile is not None:
        give_consent(profile)
        token = str(issue_tokens(profile.account).access_token)
        headers.append((b"cookie", f"access={token}".encode()))
    return WebsocketCommunicator(application, "/ws/", headers=headers)


async def connect_and_receive(communicator, trigger):
    connected, _ = await communicator.connect()
    if not connected:
        return connected, None
    await trigger()
    message = await communicator.receive_json_from(timeout=2)
    await communicator.disconnect()
    return connected, message


@pytest.mark.django_db(transaction=True)
def test_socket_receives_pushed_notification():
    from channels.db import database_sync_to_async

    profile = make_profile()
    communicator = socket_for(profile)

    async def trigger():
        await database_sync_to_async(notify)(profile, "chat.new_message", {"sender": "Neha"})

    connected, message = async_to_sync(connect_and_receive)(communicator, trigger)

    assert connected
    assert message["type"] == "notification"
    assert message["payload"]["body"] == "Neha sent you a message."


@pytest.mark.django_db(transaction=True)
def test_socket_without_cookie_is_refused():
    communicator = socket_for(None)

    async def attempt():
        connected, _ = await communicator.connect()
        return connected

    assert async_to_sync(attempt)() is False


@pytest.mark.django_db(transaction=True)
def test_banned_account_socket_is_refused():
    communicator = socket_for(make_profile(standing="BANNED"))

    async def attempt():
        connected, _ = await communicator.connect()
        return connected

    assert async_to_sync(attempt)() is False


@pytest.mark.django_db(transaction=True)
def test_foreign_origin_is_refused():
    communicator = socket_for(make_profile(), origin=b"https://evil.example")

    async def attempt():
        connected, _ = await communicator.connect()
        return connected

    assert async_to_sync(attempt)() is False


@pytest.mark.django_db(transaction=True)
def test_socket_rate_limit_closes_connection():
    profile = make_profile()
    communicator = socket_for(profile)

    async def flood():
        await communicator.connect()
        for _ in range(25):
            await communicator.send_json_to({"type": "noise"})
        output = await communicator.receive_output(timeout=2)
        return output

    output = async_to_sync(flood)()

    assert output["type"] == "websocket.close"


@pytest.mark.django_db(transaction=True)
def test_frontend_origin_is_accepted():
    from django.conf import settings

    communicator = socket_for(make_profile(), origin=settings.FRONTEND_ORIGIN.encode())

    async def attempt():
        connected, _ = await communicator.connect()
        await communicator.disconnect()
        return connected

    assert async_to_sync(attempt)() is True
