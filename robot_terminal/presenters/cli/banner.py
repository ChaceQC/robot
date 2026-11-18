from __future__ import annotations


class CliBannerPresenter:
    """CLI 启动 banner 文案。"""

    @staticmethod
    def body() -> str:
        return (
            "[cyan bold]Robot 管理 CLI[/cyan bold]\n"
            "输入: [bold]start[/bold] / [bold]stop[/bold] / [bold]restart[/bold] / "
            "[bold]messages[/bold] / [bold]command[/bold] / [bold]plugin[/bold] / "
            "[bold]table plugin_state[/bold]\n"
            "[green]唯一入口是 CLI；查看与管理类命令会进入全屏 TUI[/green]"
        )
