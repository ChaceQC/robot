from __future__ import annotations

import threading
from typing import Any
from uuid import uuid4

from robot_core.observability import logger
from robot_napcat.message import Message
from plugins.ai_talk.features import session_commands as commands
from plugins.ai_talk.messaging.images import ImageStore
from plugins.ai_talk.messaging.inputs import (
    BLACKLIST_COMMANDS, InputError, MessageSource,
    TriggerDecision, message_text, normalize_input, select_trigger,
)
from plugins.ai_talk.messaging.sending import MessageSender, ReplyTarget
from plugins.ai_talk.services import chat_client
from plugins.ai_talk.services.executor import SingleTurnExecutor
from plugins.ai_talk.sessions import state
from plugins.ai_talk.settings.config import MAX_AI_TALK
from plugins.ai_talk.settings.runtime import TalkSettings, read_settings
from plugins.gpt_image.services.generation import GenerationError, GenerationService


class TalkController:
    def __init__(self, context: Any, *, image_store: ImageStore | None = None) -> None:
        self.context = context
        self.storage = context.storage
        self.runs = context.storage.repositories.ai_run
        self.sender = MessageSender(context.reply)
        self.images = image_store or ImageStore(context.storage, context.reply)
        state.initialize_state(context.storage)

    def _decision(self, msg: Message) -> tuple[TriggerDecision | None, TalkSettings | None]:
        if not msg.is_message or not msg.user_id:
            return None, None
        text = message_text(msg).lstrip().lower()
        if not text.startswith(("#ds", "#luna")) and not any(
            isinstance(part, dict) and part.get("type") in {"at", "reply"}
            for part in msg.messages
        ):
            return None, None
        settings = read_settings(self.storage, msg.group_id if msg.is_group else None)
        return select_trigger(msg, settings, self.runs.find_reply), settings

    def matches(self, msg: Message) -> bool:
        decision, _ = self._decision(msg)
        return decision is not None and decision.control not in BLACKLIST_COMMANDS

    def matches_admin(self, msg: Message) -> bool:
        decision, _ = self._decision(msg)
        return decision is not None and decision.control in BLACKLIST_COMMANDS

    def _owner(self, msg: Message) -> bool:
        return self.context.bot.has_permission(self.context.Permission.owner, msg.user_id)

    def _notice(self, target: ReplyTarget, text: str, lease: state.SessionLease | None = None) -> None:
        if lease is not None and not state.is_current(lease):
            return
        try:
            self.sender.send_text(target, text, at_sender=target.is_group)
        except Exception as exc:
            logger.logger.warning("AI 提示发送失败 error_type=%s", type(exc).__name__)

    def handle(self, msg: Message) -> state.SessionLease | None:
        decision, settings = self._decision(msg)
        if decision is None or settings is None:
            return None
        if not self.context.bot.can_execute(msg) or not self.context.bot.has_permission(
            self.context.Permission.users, msg.user_id,
        ):
            return None
        if decision.control in BLACKLIST_COMMANDS and not self._owner(msg):
            return None
        if not decision.control and msg.is_group and commands.is_group_blacklisted(decision.provider, msg.group_id):
            return None

        source = MessageSource.from_message(msg)
        target = ReplyTarget.from_message(msg)
        run_id = uuid4().hex
        if not self.runs.create(
            run_id, source.event_key, str(msg.user_id), decision.provider,
            source.record(), settings.record_retention_days * 86400,
        ):
            return None
        if decision.control:
            self._control(msg, target, decision, run_id)
            return None

        lease: state.SessionLease | None = None
        reserved = False
        try:
            value = normalize_input(msg, decision, settings, self.runs.find_reply)
            lease, refusal = state.begin(str(msg.user_id), run_id, limit=MAX_AI_TALK, exempt=self._owner(msg))
            if lease is None:
                self.runs.update(run_id, status="failed", send_status="skipped", error_code=refusal)
                text = "你的上一轮对话还在进行，可使用 #ds 停止 或 #luna 停止。" if refusal == "busy" else (
                    f"已达到 {MAX_AI_TALK} 轮对话限额，请联系主人账号。"
                )
                self._notice(target, text)
                return None
            reserved = state.reserve_capacity(lease, settings.max_active_requests)
            if not reserved:
                self.runs.update(run_id, status="failed", send_status="skipped", error_code="capacity")
                self._notice(target, "当前对话请求较多，请稍后重试；本次未扣次数。", lease)
                state.finish(lease)
                return None
            worker = threading.Thread(
                target=SingleTurnExecutor(self.storage, self.images, self.sender).run,
                args=(value, target, lease, settings),
                name=f"ai-talk-{run_id[:8]}", daemon=True,
            )
            worker.start()
            return lease
        except Exception as exc:
            try:
                self.runs.update(run_id, status="failed", send_status="skipped", error_code=type(exc).__name__)
                self._notice(target, str(exc) if isinstance(exc, InputError) else "本轮对话未能启动，请稍后重试。", lease)
            finally:
                if lease is not None:
                    state.finish(lease)
            logger.logger.warning("AI 对话启动失败 error_type=%s", type(exc).__name__)
            return None

    def _control(self, msg: Message, target: ReplyTarget, decision: TriggerDecision, run_id: str) -> None:
        try:
            name = decision.control
            if name in BLACKLIST_COMMANDS:
                commands.manage_group_blacklist(
                    target, decision.provider, decision.command_text, self.sender, owner=self._owner(msg),
                )
            elif name == "清空对话记录":
                commands.clear_all_record(target, decision.command_text, self.sender, owner=self._owner(msg))
            elif name == "重置对话次数":
                commands.reset_times(target, decision.command_text, self.sender, owner=self._owner(msg))
            elif len(decision.command_text.split()) != 1:
                self.sender.send_text(target, "该命令不接受目标 QQ 号或其他参数。", at_sender=target.is_group)
            elif name == "查看剩余轮次":
                commands.show_remained_times(target, self.sender, owner=self._owner(msg))
            elif name == "查看历史对话":
                commands.show_history(target, self.sender)
            elif name == "重发图片":
                threading.Thread(
                    target=self._resend_images, args=(target, run_id),
                    name=f"ai-image-resend-{run_id[:8]}", daemon=True,
                ).start()
                return
            else:
                stopped = state.cancel(target.user_id)
                self.sender.send_text(
                    target, "已停止本人的本轮对话，可重新提问。" if stopped else "当前没有正在进行的对话。",
                    at_sender=target.is_group,
                )
            self.runs.update(run_id, status="completed", send_status="sent")
        except Exception as exc:
            self.runs.update(run_id, status="failed", send_status="failed", error_code=type(exc).__name__)
            logger.logger.warning("AI 管理命令失败 error_type=%s", type(exc).__name__)

    def _resend_images(self, target: ReplyTarget, run_id: str) -> None:
        try:
            service = GenerationService(self.storage, self.images)
            operation_ids = service.prepare_resend(target.user_id, run_id)
            service.deliver(
                operation_ids=operation_ids, user_id=target.user_id, run_id=run_id,
                target=target, sender=self.sender, text="重发已保存的图片，本次不再扣生图次数。",
                settings=read_settings(self.storage), explicit=True,
            )
        except Exception as exc:
            record = self.runs.get(run_id)
            if record and record["send_status"] == "pending":
                self.runs.update(run_id, status="failed", send_status="failed", error_code="image_resend_failed")
            self._notice(target, str(exc) if isinstance(exc, GenerationError) else "图片重发未完成，已有结果仍保留；请稍后重试。")
            logger.logger.warning("AI 图片重发未完成 error_type=%s", type(exc).__name__)



def register(context: Any) -> None:
    controller = TalkController(context)
    for provider in ("ds", "luna"):
        try:
            if chat_client.warm_client(provider):
                logger.logger.info("%s 客户端已初始化并启用连接复用", provider)
        except Exception as exc:
            logger.logger.warning("%s 客户端初始化失败 error_type=%s", provider, type(exc).__name__)
    context.command(
        context.CmdType.message, controller.handle, controller.matches, context.Permission.users,
        feature="ai_talk", display_name="AI 对话",
        description="按 QQ 号接续对话，支持前缀、@、引用、图片输入和会话控制。",
    )
    context.command(
        context.CmdType.message, controller.handle, controller.matches_admin, context.Permission.owner,
        feature="ai_talk", display_name="AI 群黑名单", description="管理 DS / Luna 群黑名单。",
    )
