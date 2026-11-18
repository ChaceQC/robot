from __future__ import annotations

from robot_core.persistence.repositories.ai import AiSessionRepository, AutoApplyRepository
from robot_core.persistence.repositories.ai_runtime import AiImageRepository, AiRunRepository
from robot_core.persistence.repositories.base import DumpFunc, LoadFunc, SQLiteRepository
from robot_core.persistence.repositories.group_notice import GroupNoticeRepository
from robot_core.persistence.repositories.image_operations import ImageOperationRepository
from robot_core.persistence.repositories.meta import KeyValueRepository, MetaRepository
from robot_core.persistence.repositories.permissions import CounterRepository, FeatureRepository, PermissionRepository
from robot_core.persistence.repositories.plugins import PluginStateRepository
from robot_core.persistence.repositories.scheduler import SchedulerStateRepository
from robot_core.persistence.repositories.stats import MessageStatsRepository

__all__ = [
    "AiImageRepository",
    "AiRunRepository",
    "AiSessionRepository",
    "AutoApplyRepository",
    "CounterRepository",
    "DumpFunc",
    "FeatureRepository",
    "GroupNoticeRepository",
    "ImageOperationRepository",
    "KeyValueRepository",
    "LoadFunc",
    "MessageStatsRepository",
    "MetaRepository",
    "PermissionRepository",
    "PluginStateRepository",
    "SQLiteRepository",
    "SchedulerStateRepository",
]
