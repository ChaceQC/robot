from __future__ import annotations

import logging


class NoiseFilter(logging.Filter):
    """过滤第三方噪声日志。"""

    EXCLUDED = ("urllib3.connectionpool", "websockets.protocol")

    def filter(self, record: logging.LogRecord) -> bool:
        return not any(record.name.startswith(prefix) for prefix in self.EXCLUDED)
