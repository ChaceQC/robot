from __future__ import annotations

from robot_terminal.cli.app.console import console


def check_build() -> int:
    """非交互构建检查入口，用于 `uv run robot-cli --check-build`。"""

    from robot_core.observability.logger import set_console_enabled

    try:
        set_console_enabled(False)
        from robot_core.application.bot import Bot
        from robot_core.plugins.validation.feature_manifest import PluginFeatureManifestValidator

        bot = Bot()
        manager = bot.load_plugins()
        feature_validation = PluginFeatureManifestValidator().validate(
            loaded_plugins=manager.loaded,
            command_entries=bot._entries,
        )
        static_feature_validation = PluginFeatureManifestValidator().validate_static(bot.plugin_dir)
    except Exception as exc:
        console.print(f"[red]构建检查失败：{exc}[/red]")
        return 1
    finally:
        set_console_enabled(True)

    if manager.failed:
        console.print(f"[red]构建检查失败：插件加载失败 {len(manager.failed)} 个[/red]")
        for item in manager.failed:
            console.print(f"[red]- {item.name}: {item.error}[/red]")
        return 1

    if not feature_validation.ok:
        console.print(f"[red]构建检查失败：插件小功能描述缺失 {len(feature_validation.issues)} 项[/red]")
        for issue in feature_validation.issues:
            console.print(f"[red]- {issue.plugin}/{issue.feature}: {issue.reason}[/red]")
        return 1

    if not static_feature_validation.ok:
        console.print(f"[red]构建检查失败：插件静态小功能描述缺失 {len(static_feature_validation.issues)} 项[/red]")
        for issue in static_feature_validation.issues:
            console.print(f"[red]- {issue.plugin}/{issue.feature}: {issue.reason}[/red]")
        return 1

    console.print(
        f"[green]构建检查通过[/green] "
        f"plugins={len(manager.loaded)} commands={len(bot._entries)} "
        f"features={feature_validation.checked_features} static_features={static_feature_validation.checked_features}"
    )
    return 0
