from channels.db import database_sync_to_async

from apps.chat.selectors import conversation_ids_for, is_member
from apps.chat.services import conversation_group
from apps.notifications.consumers import UserConsumer


class ChatConsumer(UserConsumer):
    async def load_extra_groups(self):
        ids = await database_sync_to_async(conversation_ids_for)(self.scope["user"].profile.pk)
        return [conversation_group(conversation_id) for conversation_id in ids]

    async def receive_json(self, content, **kwargs):
        await super().receive_json(content, **kwargs)
        if content.get("type") != "subscribe":
            return
        conversation_id = content.get("conversation_id")
        if not isinstance(conversation_id, int):
            return
        if await database_sync_to_async(is_member)(conversation_id, self.scope["user"].profile.pk):
            group = conversation_group(conversation_id)
            self.groups_joined.append(group)
            await self.channel_layer.group_add(group, self.channel_name)
