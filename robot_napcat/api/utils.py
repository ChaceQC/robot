from __future__ import annotations

from robot_napcat.reply import Reply


class ReplyProxy:
    """稳定的 Reply 代理。

    插件通常使用 `from robot_napcat.api.utils import reply`。如果这里直接暴露
    `Reply()` 实例，那么 CLI 在同一进程内 restart 后，插件里已经导入的
    `reply` 仍会指向旧对象。代理对象本身保持不变，只替换内部 target。
    """

    def __init__(self) -> None:
        self._target: Reply | None = None

    def bind(self, target: Reply) -> None:
        self._target = target

    def unbind(self, target: Reply) -> None:
        if self._target is target:
            self._target = None

    def __getattr__(self, name: str):
        if self._target is None:
            self._target = Reply()
        return getattr(self._target, name)


reply = ReplyProxy()


def bind_reply(target: Reply) -> None:
    reply.bind(target)


def unbind_reply(target: Reply) -> None:
    reply.unbind(target)
