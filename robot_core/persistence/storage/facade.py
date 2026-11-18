from __future__ import annotations

from robot_core.persistence.storage.access import AccessStorageMixin
from robot_core.persistence.storage.context import SQLiteStorageContext
from robot_core.persistence.storage.meta import MetaStorageMixin
from robot_core.persistence.storage.plugins import PluginStorageMixin
from robot_core.persistence.storage.runtime import RuntimeStorageMixin
from robot_core.persistence.storage.sessions import SessionStorageMixin


class SQLiteStorage(
    SQLiteStorageContext,
    MetaStorageMixin,
    AccessStorageMixin,
    SessionStorageMixin,
    RuntimeStorageMixin,
    PluginStorageMixin,
):
    """SQLite 业务存储 Facade。

    职责边界：
    - `SQLiteStorageContext` 负责数据库路径、连接、Schema 和 Repository bundle。
    - 各业务 mixin 只保留公开 Facade 方法，并委托给对应 Repository。
    - 不直接承载业务表 SQL。
    """
