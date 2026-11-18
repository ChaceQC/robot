from __future__ import annotations

import re
import smtplib
import threading
from email.header import Header
from email.mime.text import MIMEText

from robot_core.configuration.config.models import EmailConfig
from robot_core.observability import logger


log = logger.get_logger("bot")


class EmailNotifier:
    """SMTP 邮件提醒服务。"""

    _HOSTNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]*[A-Za-z0-9]$|^[A-Za-z0-9]$")

    def __init__(self, config: EmailConfig) -> None:
        self.config = config

    @property
    def ready(self) -> bool:
        return self.config.ready

    def send_async(self, subject: str, body: str) -> bool:
        """后台发送邮件，避免 SMTP 等待阻塞 WebSocket 自动重连。"""

        if not self.ready:
            log.debug("邮件提醒未启用或配置不完整，跳过发送 subject=%s", subject)
            return False
        thread = threading.Thread(
            target=self.send,
            args=(subject, body),
            name="robot-email-notifier",
            daemon=True,
        )
        thread.start()
        return True

    def send(self, subject: str, body: str) -> bool:
        if not self.ready:
            return False

        message = MIMEText(body, "plain", "utf-8")
        message["Subject"] = Header(subject, "utf-8")
        message["From"] = self.config.sender_email
        message["To"] = self.config.to_email

        server: smtplib.SMTP_SSL | None = None
        try:
            server = smtplib.SMTP_SSL(
                self.config.smtp_server,
                self.config.smtp_port,
                local_hostname=self._safe_local_hostname(self.config.local_hostname),
                timeout=self.config.timeout_seconds,
            )
            server.command_encoding = "utf-8"
            server.login(self.config.sender_email, self.config.password)
            server.sendmail(self.config.sender_email, [self.config.to_email], message.as_string())
            try:
                server.quit()
            except smtplib.SMTPException as exc:
                log.debug("SMTP QUIT 阶段出现非致命异常: %s", exc)
            log.info("邮件提醒已发送 subject=%s to=%s", subject, self.config.to_email)
            return True
        except Exception as exc:
            log.exception("邮件提醒发送失败 subject=%s error=%s", subject, exc)
            return False
        finally:
            if server is not None:
                try:
                    server.close()
                except Exception:
                    pass

    @classmethod
    def _safe_local_hostname(cls, configured: str) -> str:
        """
        SMTP HELO/EHLO 的 local_hostname 必须是 ASCII。

        这里不能使用 Bot 的 host 配置；也不能依赖本机 hostname，因为 Windows
        电脑名可能是中文。中文或非法主机名统一降级为固定英文名。
        """

        value = (configured or "robot.local").strip()
        try:
            value.encode("ascii")
        except UnicodeEncodeError:
            return "robot.local"
        if not cls._HOSTNAME_RE.fullmatch(value):
            return "robot.local"
        return value
