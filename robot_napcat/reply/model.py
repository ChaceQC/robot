from __future__ import annotations

from robot_core.configuration.config import Config
from robot_napcat.api.client import NapCatClient
from robot_napcat.message_parts.builder import MessageBuilder
from robot_napcat.reply_parts.action_services import NapCatActionServices
from robot_napcat.reply_parts.actions import NapCatActionMixin
from robot_napcat.reply_parts.lookup import NapCatLookupMixin
from robot_napcat.reply_parts.lookup_services import NapCatLookupServices
from robot_napcat.reply_parts.planner import MessageSendPlanner
from robot_napcat.reply_parts.sending import NapCatMessageSenderMixin


class Reply(NapCatMessageSenderMixin, NapCatLookupMixin, NapCatActionMixin, NapCatClient):
    """NapCat Reply 门面。

    - `NapCatClient`：WebSocket/HTTP 请求、API 错误处理、缓存。
    - `NapCatMessageSenderMixin`：普通消息与合并转发发送。
    - `NapCatLookupMixin`：资料、消息、历史记录查询。
    - `NapCatActionMixin`：点赞、群管理、请求处理等动作。
    """

    def __init__(self, config: Config | None = None) -> None:
        super().__init__(config)
        self.message_builder = MessageBuilder(
            self_id=self.self_id,
            nickname_resolver=self._node_nickname,
        )
        self.message_send_planner = MessageSendPlanner(self.message_builder)
        self._action_services = NapCatActionServices.create(self)
        self._lookup_services = NapCatLookupServices.create(self)


if __name__ == "__main__":
    print(Reply().get_friend_list())
