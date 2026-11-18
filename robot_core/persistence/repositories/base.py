from __future__ import annotations

import sqlite3
import time
from typing import Any, Callable


DumpFunc = Callable[[Any], bytes]
LoadFunc = Callable[[bytes | memoryview | None, Any], Any]


class SQLiteRepository:
    """SQLite Repository 基类。

    Repository 只负责各自业务表的数据访问，不负责打开/关闭数据库连接，也不负责 Schema 初始化。
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        lock: Any,
        dumps: DumpFunc,
        loads: LoadFunc,
    ) -> None:
        self.conn = conn
        self.lock = lock
        self.dumps = dumps
        self.loads = loads

    @staticmethod
    def now() -> float:
        return time.time()
