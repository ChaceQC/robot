from __future__ import annotations

from robot_core.observability import logger
from robot_core.plugins.domain.models import FailedPlugin, LoadedPlugin


log = logger.get_logger("plugin_runtime")


class PluginLoadRecords:
    """插件加载结果记录器。

    统一维护 loaded/failed 列表，并集中输出加载汇总与失败日志。
    """

    def __init__(self) -> None:
        self.loaded: list[LoadedPlugin] = []
        self.failed: list[FailedPlugin] = []

    def record(self, result: LoadedPlugin | FailedPlugin | None) -> None:
        if isinstance(result, LoadedPlugin):
            self.loaded.append(result)
        elif isinstance(result, FailedPlugin):
            self.failed.append(result)

    def record_failures(self, failures: list[FailedPlugin]) -> None:
        if failures:
            latest = {failure.name: failure for failure in self.failed}
            latest.update((failure.name, failure) for failure in failures)
            self.failed = list(latest.values())

    def replace_loaded(self, loaded: list[LoadedPlugin]) -> None:
        self.loaded = list(loaded)
        loaded_names = {plugin.name for plugin in loaded}
        self.failed = [failure for failure in self.failed if failure.name not in loaded_names]

    def log_summary(self) -> None:
        log.info("插件加载完成 success=%s failed=%s", len(self.loaded), len(self.failed))
        self.log_failures()

    def log_failures(self) -> None:
        for failed in self.failed:
            log.error("插件加载失败 name=%s path=%s error=%s", failed.name, failed.path, failed.error)
