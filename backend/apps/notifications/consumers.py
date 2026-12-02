import time

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.notifications.presence import socket_closed, socket_opened, user_group

MAX_MESSAGES_PER_WINDOW = 20
WINDOW_SECONDS = 10
POLICY_VIOLATION = 4008
UNAUTHORISED = 4401


class UserConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if user is None or not user.is_authenticated:
            await self.close(code=UNAUTHORISED)
            return
        self.groups_joined = [user_group(user.profile.pk), *await self.load_extra_groups()]
        for group in self.groups_joined:
            await self.channel_layer.group_add(group, self.channel_name)
        self.window_started = time.monotonic()
        self.messages_in_window = 0
        self.profile_id = user.profile.pk
        await sync_to_async(socket_opened)(self.profile_id)
        await self.accept()

    async def load_extra_groups(self):
        return []

    async def disconnect(self, code):
        for group in getattr(self, "groups_joined", []):
            await self.channel_layer.group_discard(group, self.channel_name)
        if getattr(self, "profile_id", None):
            await sync_to_async(socket_closed)(self.profile_id)

    async def receive_json(self, content, **kwargs):
        now = time.monotonic()
        if now - self.window_started > WINDOW_SECONDS:
            self.window_started = now
            self.messages_in_window = 0
        self.messages_in_window += 1
        if self.messages_in_window > MAX_MESSAGES_PER_WINDOW:
            await self.close(code=POLICY_VIOLATION)
            return
        if content.get("type") == "ping":
            await self.send_json({"type": "pong"})

    async def push(self, event):
        await self.send_json({"type": event["event"], "payload": event["payload"]})
