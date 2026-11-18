"""一键开启 ai_talk 的 @、引用、看图及对话内生图/编辑。

保留其他设置，同步已有群级开关。缺少图片服务配置时交互输入，Key 隐藏输入；
图片服务配置保存到 Windows 当前用户环境变量，默认模型为 gpt-image-2.5。
脚本不启动机器人、不请求模型或生成图片。
"""
from __future__ import annotations

import argparse
import ctypes
import getpass
import logging
import os
import sys
import warnings
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugins.ai_talk.settings.runtime import PROVIDERS, SETTINGS_NAMESPACE
from robot_core.persistence.storage import SQLiteStorage


TRIGGER_SETTINGS = {
    "mention_enabled": True,
    "reply_enabled": True,
    "reply_others_enabled": True,
}
IMAGE_ENV_NAMES = ("GPT_IMAGE_BASE_URL", "GPT_IMAGE_API_KEY", "GPT_IMAGE_MODEL")


class SetupError(RuntimeError):
    """可展示的固定错误说明，不包含配置值。"""


def enable_features(storage: SQLiteStorage) -> int:
    """一次事务更新 global 和已有群覆盖，使用项目原有的 BLOB 序列化。"""
    repository = storage.repositories.kv
    with repository.lock, repository.conn:
        repository.conn.execute("BEGIN IMMEDIATE")
        group_keys = [row["key"] for row in repository.conn.execute(
            "SELECT key FROM kv_store WHERE namespace=? AND key LIKE 'group:%'",
            (SETTINGS_NAMESPACE,),
        )]
        for key in ("global", *group_keys):
            current = repository.get(SETTINGS_NAMESPACE, key, {})
            if not isinstance(current, dict):
                raise SetupError("global 或群级设置不是 JSON 对象；本次开关更新已回滚，请先修正该记录。")
            changes = dict(TRIGGER_SETTINGS)
            if key == "global":
                changes.update(
                    image_input_providers=list(PROVIDERS),
                    image_generation_enabled=True,
                )
            # 不调用逐条提交的 set_value，避免群级更新失败时留下部分修改。
            repository.conn.execute(
                """
                INSERT INTO kv_store(namespace, key, value, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(namespace, key) DO UPDATE SET
                    value=excluded.value, updated_at=excluded.updated_at
                """,
                (SETTINGS_NAMESPACE, key, repository.dumps({**current, **changes}), repository.now()),
            )
    return len(group_keys)


def read_image_environment(name: str) -> str:
    """只读取指定变量；当前进程优先，其次是 Windows 用户环境。"""
    import winreg

    value = os.environ.get(name, "").strip()
    if value:
        return value
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as environment:
            value, _ = winreg.QueryValueEx(environment, name)
            return value.strip() if isinstance(value, str) else ""
    except FileNotFoundError:
        return ""


def configure_image_service() -> None:
    if os.name != "nt":
        raise SetupError("图片服务配置的持久化适用于 Windows，请在部署机器的 PowerShell 中运行此脚本。")
    import winreg

    values = {name: read_image_environment(name) for name in IMAGE_ENV_NAMES}
    missing = [name for name in IMAGE_ENV_NAMES[:2] if not values[name]]
    if missing and not sys.stdin.isatty():
        raise SetupError("图片服务缺少 " + "、".join(missing) + "；请在交互式 PowerShell 中运行以安全输入。")
    if not values["GPT_IMAGE_BASE_URL"]:
        values["GPT_IMAGE_BASE_URL"] = input("图片服务 Base URL（例如 https://服务地址/v1）：").strip()
    try:
        url = urlsplit(values["GPT_IMAGE_BASE_URL"])
        valid_url = url.scheme in {"http", "https"} and bool(url.hostname)
        valid_url = valid_url and not (url.username or url.password or url.query or url.fragment)
    except ValueError:
        valid_url = False
    if not valid_url:
        raise SetupError("图片服务地址应为 HTTP(S) Base URL，鉴权信息请单独填入 Key。")
    if not values["GPT_IMAGE_API_KEY"]:
        with warnings.catch_warnings():
            # 终端无法隐藏输入时直接停止，禁止 getpass 回退到明文回显。
            warnings.simplefilter("error", getpass.GetPassWarning)
            values["GPT_IMAGE_API_KEY"] = getpass.getpass("图片服务 API Key（隐藏输入）：").strip()
    if not values["GPT_IMAGE_API_KEY"]:
        raise SetupError("图片服务 Key 不能为空；已开启的功能开关会保留，可重新运行脚本完成配置。")
    values["GPT_IMAGE_MODEL"] = values["GPT_IMAGE_MODEL"] or "gpt-image-2.5"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as environment:
        for name, value in values.items():
            winreg.SetValueEx(environment, name, 0, winreg.REG_SZ, value)
    os.environ.update(values)
    # 通知桌面后，新打开的终端可以继承用户环境；不能更改已运行的机器人环境。
    ctypes.windll.user32.SendMessageTimeoutW(
        0xFFFF, 0x001A, 0, ctypes.c_wchar_p("Environment"), 0x0002, 1000, None,
    )


def main() -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.disable(logging.CRITICAL)
    try:
        storage = SQLiteStorage()
        try:
            groups = enable_features(storage)
        finally:
            storage.close()
        print("已开启：@机器人对话、引用 AI 回复续聊、引用他人的 AI 回复触发。")
        print("已开启：DS/Luna 图片输入，以及对话内生成/编辑图片。")
        print(f"已同步 {groups} 条现有群级配置，其他设置保持原值。")
        configure_image_service()
        print("图片服务配置已保存到 Windows 当前用户环境变量，未显示密钥。")
        print("请完整退出机器人及启动它的终端，重新打开 PowerShell，再启动 robot-cli 和 bot。")
        print("脚本只开启配置；实际看图能力取决于聊天上游，图片服务尚未发起请求验证。")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\n输入已取消；已写入的开关会保留，可重新运行脚本完成图片服务配置。", file=sys.stderr)
        return 1
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        # 任意底层错误也只输出类型，避免数据库内容、地址或凭据进入终端。
        print(f"设置未全部完成，错误类型：{type(exc).__name__}。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
