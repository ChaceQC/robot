from __future__ import annotations


class CliBannerPresenter:
    """CLI 启动 banner 文案。"""

    @staticmethod
    def body() -> str:
        return (
            "[cyan bold]Robot 管理 CLI[/cyan bold]\n"
            "输入: [bold]bot start[/bold] / [bold]bot stop[/bold] / [bold]bot restart[/bold] / "
            "[bold]messages[/bold] / [bold]command[/bold] / [bold]plugin[/bold] / "
            "[bold]table plugin_state[/bold]\n"
            "[green]查看日志和管理数据会进入全屏 TUI[/green]"
        )
