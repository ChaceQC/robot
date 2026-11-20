from __future__ import annotations

import argparse

from robot_core.application.factory import BotServiceFactory


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="robot", description="运行 NapCat QQ 机器人")
    parser.add_argument("command", choices=["run"], help="在前台连接 NapCat 并处理事件")
    parser.parse_args(argv)

    try:
        BotServiceFactory().create_bot().run()
    except KeyboardInterrupt:
        pass
