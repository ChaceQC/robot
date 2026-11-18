from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class EmailConfig:
    enabled: bool
    smtp_server: str
    smtp_port: int
    sender_email: str
    password: str
    to_email: str
    local_hostname: str
    timeout_seconds: int

    @property
    def ready(self) -> bool:
        return bool(
            self.enabled
            and self.smtp_server
            and self.smtp_port
            and self.sender_email
            and self.password
            and self.to_email
        )


@dataclass(frozen=True, slots=True)
class BotConfig:
    host: str
    ws_port: int
    ws_token: str
    http_port: int
    http_token: str
    self_id: str
    owner_id: str
    using_black: bool
    using_white: bool
    per_min_max: int
    database_path: Path
    plugin_dir: Path
    auto_install_dependencies: bool
    log_level: str
    email: EmailConfig

    @property
    def http_url(self) -> str:
        return f"http://{self.host}:{self.http_port}"

    @property
    def http_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.http_token}"} if self.http_token else {}

    @property
    def ws_url(self) -> str:
        token = f"?access_token={self.ws_token}" if self.ws_token else ""
        return f"ws://{self.host}:{self.ws_port}{token}"
