from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from robot_core.persistence.repositories import (
    AiImageRepository,
    AiRunRepository,
    AiSessionRepository,
    AutoApplyRepository,
    CounterRepository,
    DumpFunc,
    FeatureRepository,
    GroupNoticeRepository,
    ImageOperationRepository,
    KeyValueRepository,
    LoadFunc,
    MessageStatsRepository,
    MetaRepository,
    PermissionRepository,
    PluginStateRepository,
    SchedulerStateRepository,
)


@dataclass(frozen=True, slots=True)
class SQLiteStorageRepositories:
    """SQLiteStorage 使用的 Repository bundle。"""

    meta: MetaRepository
    kv: KeyValueRepository
    permission: PermissionRepository
    feature: FeatureRepository
    group_notice: GroupNoticeRepository
    counter: CounterRepository
    auto_apply: AutoApplyRepository
    ai_session: AiSessionRepository
    ai_run: AiRunRepository
    ai_image: AiImageRepository
    image_operation: ImageOperationRepository
    message_stats: MessageStatsRepository
    scheduler_state: SchedulerStateRepository
    plugin_state: PluginStateRepository

    @classmethod
    def create(
        cls,
        conn: sqlite3.Connection,
        lock: Any,
        dumps: DumpFunc,
        loads: LoadFunc,
    ) -> SQLiteStorageRepositories:
        args = (conn, lock, dumps, loads)
        return cls(
            meta=MetaRepository(*args),
            kv=KeyValueRepository(*args),
            permission=PermissionRepository(*args),
            feature=FeatureRepository(*args),
            group_notice=GroupNoticeRepository(*args),
            counter=CounterRepository(*args),
            auto_apply=AutoApplyRepository(*args),
            ai_session=AiSessionRepository(*args),
            ai_run=AiRunRepository(*args),
            ai_image=AiImageRepository(*args),
            image_operation=ImageOperationRepository(*args),
            message_stats=MessageStatsRepository(*args),
            scheduler_state=SchedulerStateRepository(*args),
            plugin_state=PluginStateRepository(*args),
        )
