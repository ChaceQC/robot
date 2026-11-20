from __future__ import annotations

from configparser import Error as ConfigError

from robot_core.configuration.config.defaults import CONFIG_PATH
from robot_core.configuration.store import ConfigStore
from robot_core.foundation.paths import PLUGIN_DIR, rel
from robot_core.plugins.validation.feature_manifest import PluginFeatureManifestValidator
from robot_terminal.cli.app.console import console


def check_build() -> int:
    """静态检查插件声明，用于 `uv run robot-cli --check-build`。"""

    try:
        store = ConfigStore(CONFIG_PATH)
        plugin_dir = rel(store.get("Plugins", "directory", fallback=str(PLUGIN_DIR)))
        validation = PluginFeatureManifestValidator().validate_static(plugin_dir)
    except (ConfigError, OSError, ValueError):
        console.print("[red]构建检查失败：无法读取配置或插件目录[/red]")
        return 1

    if not validation.ok:
        console.print(f"[red]构建检查失败：插件声明有 {len(validation.issues)} 项问题[/red]")
        for issue in validation.issues:
            console.print(f"- {issue.plugin}/{issue.feature}: {issue.reason}", style="red", markup=False)
        return 1

    console.print(f"[green]构建检查通过[/green] static_features={validation.checked_features}")
    return 0
