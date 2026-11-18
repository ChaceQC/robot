"""ai_talk 部署前检查。默认只读；--probe 才请求模型和 NapCat 状态。

只输出允许展示的状态、设置和用量，不输出凭据、地址、会话或上游错误正文。
此脚本不启动机器人、不迁移数据库、不生成图片，也不发送 QQ 消息。
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugins._shared.ai_media.config import get_settings
from plugins.ai_talk.settings.providers import provider_profile
from plugins.ai_talk.settings.runtime import TalkSettings, read_settings
from robot_core.configuration.config.facade import Config


TABLES = ("ai_sessions", "ai_runs", "ai_images", "ai_image_operations", "ai_image_uses")
RUN_COLUMNS = ("usage", "checkpoint", "delivery")


def error_record(exc: Exception) -> dict[str, Any]:
    status = getattr(exc, "status_code", None)
    return {
        "status": "error", "error_type": type(exc).__name__,
        "http_status": status if type(status) is int else None,
    }


def check_database(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"status": "missing", "schema_ready": False}
    # 不使用 SQLiteStorage：它会在打开时执行建表和迁移。
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        columns = {row[1] for row in connection.execute("PRAGMA table_info(ai_runs)")}
        missing_tables = [name for name in TABLES if name not in tables]
        missing_columns = [name for name in RUN_COLUMNS if name not in columns]

        class SettingsReader:
            def get_value(self, namespace: str, key: str, default: Any) -> Any:
                if "kv_store" not in tables:
                    return default
                row = connection.execute(
                    "SELECT value FROM kv_store WHERE namespace=? AND key=?", (namespace, key),
                ).fetchone()
                return json.loads(row[0]) if row else default

        return {
            "status": "read_only", "schema_ready": not (missing_tables or missing_columns),
            "missing_tables": missing_tables, "missing_run_columns": missing_columns,
            # read_settings 仅接受白名单内的非敏感字段，不输出原始 KV。
            "global_settings": asdict(read_settings(SettingsReader())),
            "group_override_records": connection.execute(
                "SELECT COUNT(*) FROM kv_store WHERE namespace='ai_talk_settings' AND key LIKE 'group:%'",
            ).fetchone()[0] if "kv_store" in tables else 0,
        }
    finally:
        connection.close()


def check_provider(provider: str, *, probe: bool = False) -> dict[str, Any]:
    profile = provider_profile(provider)
    result: dict[str, Any] = {
        "key_present": bool(os.getenv(profile.key_env, "").strip()),
        "url_present": bool(profile.base_url),
    }
    result["configured"] = result["key_present"] and result["url_present"]
    result["status"] = "not_probed" if result["configured"] else "not_configured"
    if not probe or not result["configured"]:
        return result

    from plugins.ai_talk.services import chat_client
    from plugins.ai_talk.services.context import select_context
    from plugins.ai_talk.services.usage import summarize_usage

    started = time.monotonic()
    try:
        selection = select_context([{"role": "user", "content": "仅回复 OK。"}], TalkSettings())
        request = chat_client.build_completion_request(selection, "0", provider, profile=profile)
        request.update(tool_choice="none", max_output_tokens=128)
        client = chat_client.get_client(provider, profile=profile).with_options(
            timeout=min(15.0, profile.timeout_seconds), max_retries=0,
        )
        response = chat_client.stream_completion(client, request)
        result.update(
            status=response.status, error_code=response.error_code,
            finish_reason=response.finish_reason, has_text=bool(response.message.get("content")),
            usage=summarize_usage([{
                **response.usage.record(), "total_seconds": response.total_seconds,
            }]),
        )
    except Exception as exc:
        result.update(error_record(exc))
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


def check_napcat(config: Config, *, probe: bool = False) -> dict[str, Any]:
    if not probe:
        return {"status": "not_probed", "delivery": "not_tested"}
    import requests

    started = time.monotonic()
    try:
        with requests.post(
            config.http_url + "/get_status", headers=config.http_headers,
            json={}, timeout=5, allow_redirects=False,
        ) as response:
            result: dict[str, Any] = {"http_status": response.status_code, "status": "http_failed"}
            if response.status_code == 200:
                body = response.json()
                data = body.get("data") if isinstance(body, dict) else None
                result["status"] = "unconfirmed"
                if isinstance(data, dict) and body.get("status") == "ok" and body.get("retcode") == 0:
                    result.update({name: data.get(name) if type(data.get(name)) is bool else None
                                   for name in ("online", "good")})
                    if result["online"] is True and result["good"] is True:
                        result["status"] = "online"
                    elif result["online"] is False or result["good"] is False:
                        result["status"] = "offline"
    except Exception as exc:
        result = error_record(exc)
    result.update(delivery="not_tested", elapsed_seconds=round(time.monotonic() - started, 3))
    return result


def collect_report(*, probe: bool = False) -> dict[str, Any]:
    config = Config()
    report: dict[str, Any] = {
        "scope": "preflight_only",
        "checked_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "network_probes": probe,
    }
    for provider in ("ds", "luna"):
        try:
            report[provider] = check_provider(provider, probe=probe)
        except Exception as exc:
            report[provider] = error_record(exc)
    base_url, api_key, model, _ = get_settings()
    report["image_service"] = {
        "configured": bool(base_url and api_key), "key_present": bool(api_key),
        "url_present": bool(base_url), "model_is_default": model == "gpt-image-2.5",
        "status": "not_probed" if base_url and api_key else "not_configured",
    }
    try:
        report["database"] = check_database(config.database_path)
    except Exception as exc:
        report["database"] = error_record(exc)
    report["napcat"] = check_napcat(config, probe=probe)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="每个已配置入口做一次最小文本请求，并查询 NapCat 状态")
    arguments = parser.parse_args(argv)
    # SDK debug 日志也可能含配置或请求内容；诊断只保留本脚本的白名单输出。
    logging.disable(logging.CRITICAL)
    try:
        report = collect_report(probe=arguments.probe)
    except Exception as exc:
        print(json.dumps(error_record(exc), ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # 0 表示成功生成检查报告；不表示上游、投递或用户验收通过。
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
