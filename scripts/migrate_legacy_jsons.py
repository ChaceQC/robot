from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from robot_core.configuration.config import Config
from robot_core.persistence.storage import SQLiteStorage


DEFAULT_LEGACY_JSON_DIR = Path(r"F:\robot\jsons")

PERMISSION_JSONS = {
    "admin_id.json": "admin",
    "black_group_id.json": "black_group",
    "black_user_id.json": "black_user",
    "white_group_id.json": "white_group",
    "white_user_id.json": "white_user",
}

FEATURE_LIST_JSONS = {
    "ai_summary.json": "ai_summary_users",
    "auto_apply.json": "auto_apply_group",
    "bilibili_group.json": "bilibili_group",
    "sup_group.json": "sup_group",
}

RESOURCE_FILE_MAPPINGS = {
    "user_menu.json": PROJECT_ROOT / "plugins" / "core_basic" / "resources" / "user_menu.json",
    "user_menu.html": PROJECT_ROOT / "plugins" / "core_basic" / "resources" / "user_menu.html",
    "emoji.json": PROJECT_ROOT / "plugins" / "repeater" / "resources" / "emoji.json",
    "custom_dict.txt": PROJECT_ROOT / "plugins" / "wordcloud" / "resources" / "custom_dict.txt",
    "game_dict.txt": PROJECT_ROOT / "plugins" / "wordcloud" / "resources" / "game_dict.txt",
    "merge.txt": PROJECT_ROOT / "plugins" / "wordcloud" / "resources" / "merge.txt",
    "stopwords.txt": PROJECT_ROOT / "plugins" / "wordcloud" / "resources" / "stopwords.txt",
    "report.html": PROJECT_ROOT / "plugins" / "core_system_info" / "resources" / "report.html",
}


@dataclass(slots=True)
class MigrationRow:
    name: str
    source: int = 0
    imported: int = 0
    skipped: int = 0
    missing: bool = False
    note: str = ""


class LegacyJsonMigrator:
    def __init__(
        self,
        source_dir: Path,
        database_path: Path,
        *,
        dry_run: bool = False,
        overwrite: bool = False,
        include_resources: bool = False,
    ) -> None:
        self.source_dir = source_dir
        self.database_path = database_path
        self.dry_run = dry_run
        self.overwrite = overwrite
        self.include_resources = include_resources
        self.rows: list[MigrationRow] = []
        self._storage: SQLiteStorage | None = None

    def run(self) -> list[MigrationRow]:
        try:
            self._migrate_permissions()
            self._migrate_feature_lists()
            self._migrate_baned_titles()
            self._migrate_to_img_counters()
            self._migrate_auto_apply_refusals()
            self._migrate_ai_sessions()
            self._migrate_scheduler_state()
            if self.include_resources:
                self._copy_resources()
            return self.rows
        finally:
            if self._storage is not None:
                self._storage.close()

    @property
    def storage(self) -> SQLiteStorage:
        if self.dry_run:
            raise RuntimeError("dry-run 模式不打开 SQLiteStorage")
        if self._storage is None:
            self._storage = SQLiteStorage(self.database_path)
        return self._storage

    def _path(self, file_name: str) -> Path:
        return self.source_dir / file_name

    def _read_json(self, file_name: str, default: Any) -> tuple[bool, Any]:
        path = self._path(file_name)
        if not path.exists():
            return False, default
        with path.open("r", encoding="utf-8-sig") as f:
            return True, json.load(f)

    def _append(
        self,
        name: str,
        *,
        source: int = 0,
        imported: int = 0,
        skipped: int = 0,
        missing: bool = False,
        note: str = "",
    ) -> None:
        self.rows.append(
            MigrationRow(
                name=name,
                source=source,
                imported=imported,
                skipped=skipped,
                missing=missing,
                note=note,
            )
        )

    def _migrate_permissions(self) -> None:
        for file_name, kind in PERMISSION_JSONS.items():
            exists, raw = self._read_json(file_name, [])
            if not exists:
                self._append(f"permissions.{kind}", missing=True, note=file_name)
                continue
            subject_ids = normalize_string_list(raw)
            if self.dry_run:
                self._append(f"permissions.{kind}", source=len(subject_ids), imported=len(subject_ids))
                continue

            existing = self.storage.permissions(kind)
            imported = 0
            skipped = 0
            for subject_id in subject_ids:
                if subject_id in existing and not self.overwrite:
                    skipped += 1
                    continue
                self.storage.add_permission(kind, subject_id)
                imported += 1
            self._append(f"permissions.{kind}", source=len(subject_ids), imported=imported, skipped=skipped)

    def _migrate_feature_lists(self) -> None:
        for file_name, namespace in FEATURE_LIST_JSONS.items():
            exists, raw = self._read_json(file_name, [])
            if not exists:
                self._append(f"feature_items.{namespace}", missing=True, note=file_name)
                continue
            items = normalize_string_list(raw)
            if self.dry_run:
                self._append(f"feature_items.{namespace}", source=len(items), imported=len(items))
                continue

            existing = set(self.storage.feature_items(namespace))
            imported = 0
            skipped = 0
            for item in items:
                if item in existing and not self.overwrite:
                    skipped += 1
                    continue
                self.storage.set_feature_item(namespace, item, True)
                imported += 1
            self._append(f"feature_items.{namespace}", source=len(items), imported=imported, skipped=skipped)

    def _migrate_baned_titles(self) -> None:
        exists, raw = self._read_json("baned_titles.json", {})
        if not exists:
            self._append("feature_items.baned_titles", missing=True, note="baned_titles.json")
            return
        if not isinstance(raw, dict):
            self._append("feature_items.baned_titles", note="格式不是对象，已跳过")
            return
        title_modes = {str(title): normalize_int(mode, 1) for title, mode in raw.items()}
        if self.dry_run:
            self._append(
                "feature_items.baned_titles",
                source=len(title_modes),
                imported=len(title_modes),
            )
            return

        existing = self.storage.feature_map("baned_titles")
        imported = 0
        skipped = 0
        for title, mode in title_modes.items():
            if title in existing and not self.overwrite:
                skipped += 1
                continue
            self.storage.set_feature_item("baned_titles", title, mode)
            imported += 1
        self._append("feature_items.baned_titles", source=len(title_modes), imported=imported, skipped=skipped)

    def _migrate_to_img_counters(self) -> None:
        exists, raw = self._read_json("to_img.json", {})
        if not exists:
            self._append("usage_counters.to_img", missing=True, note="to_img.json")
            return
        if not isinstance(raw, dict):
            self._append("usage_counters.to_img", note="格式不是对象，已跳过")
            return
        counters = {str(user_id): normalize_int(count, 0) for user_id, count in raw.items()}
        if self.dry_run:
            self._append("usage_counters.to_img", source=len(counters), imported=len(counters))
            return

        existing = self.storage.counters("to_img")
        imported = 0
        skipped = 0
        for user_id, count in counters.items():
            if user_id in existing and not self.overwrite:
                skipped += 1
                continue
            self.storage.set_counter("to_img", user_id, count)
            imported += 1
        self._append("usage_counters.to_img", source=len(counters), imported=imported, skipped=skipped)

    def _migrate_auto_apply_refusals(self) -> None:
        exists, raw = self._read_json("auto_apply_refused.json", {})
        if not exists:
            self._append("auto_apply_refusals", missing=True, note="auto_apply_refused.json")
            return
        refusals = normalize_refusals(raw)
        if self.dry_run:
            self._append("auto_apply_refusals", source=len(refusals), imported=len(refusals))
            return

        existing = self.storage.all_refusals()
        imported = 0
        skipped = 0
        for user_id, item in refusals.items():
            if user_id in existing and not self.overwrite:
                skipped += 1
                continue
            self.storage.set_refusal(user_id, item["times"], item["time"])
            imported += 1
        self._append("auto_apply_refusals", source=len(refusals), imported=imported, skipped=skipped)

    def _migrate_ai_sessions(self) -> None:
        exists, raw = self._read_json("ai_messages.json", {})
        if not exists:
            self._append("ai_sessions", missing=True, note="ai_messages.json")
            return
        sessions = normalize_ai_sessions(raw)
        if self.dry_run:
            self._append("ai_sessions", source=len(sessions), imported=len(sessions))
            return

        existing = self.storage.load_ai_sessions()
        imported = 0
        skipped = 0
        for user_id, session in sessions.items():
            if user_id in existing and not self.overwrite:
                skipped += 1
                continue
            self.storage.save_ai_session(user_id, session)
            imported += 1
        self._append("ai_sessions", source=len(sessions), imported=imported, skipped=skipped)

    def _migrate_scheduler_state(self) -> None:
        exists, raw = self._read_json("tasks.json", None)
        if not exists:
            self._append("scheduled_state.tasks", missing=True, note="tasks.json")
            return
        if not isinstance(raw, list):
            self._append("scheduled_state.tasks", note="格式不是列表，已跳过")
            return
        source_count = max(len(raw) - 1, 0)
        if self.dry_run:
            self._append("scheduled_state.tasks", source=source_count, imported=1)
            return

        existing = self.storage.load_scheduler_state(None)
        if existing is not None and not self.overwrite:
            self._append("scheduled_state.tasks", source=source_count, skipped=1)
            return
        self.storage.save_scheduler_state(raw)
        self._append("scheduled_state.tasks", source=source_count, imported=1)

    def _copy_resources(self) -> None:
        for file_name, target_path in RESOURCE_FILE_MAPPINGS.items():
            source_path = self._path(file_name)
            if not source_path.exists():
                self._append(f"resource.{file_name}", missing=True, note=str(target_path.relative_to(PROJECT_ROOT)))
                continue
            if target_path.exists() and not self.overwrite:
                self._append(f"resource.{file_name}", source=1, skipped=1, note=str(target_path.relative_to(PROJECT_ROOT)))
                continue
            if not self.dry_run:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_path, target_path)
            self._append(f"resource.{file_name}", source=1, imported=1, note=str(target_path.relative_to(PROJECT_ROOT)))


def normalize_string_list(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    result: list[str] = []
    for item in raw:
        value = str(item).strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def normalize_int(raw: Any, default: int) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def normalize_float(raw: Any, default: float) -> float:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def normalize_refusals(raw: Any) -> dict[str, dict[str, float | int]]:
    if not isinstance(raw, dict):
        return {}
    result: dict[str, dict[str, float | int]] = {}
    for user_id, item in raw.items():
        if not isinstance(item, dict):
            continue
        result[str(user_id)] = {
            "times": normalize_int(item.get("times"), 0),
            "time": normalize_float(item.get("time", item.get("last_time")), 0.0),
        }
    return result


def normalize_ai_sessions(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    sessions: dict[str, dict[str, Any]] = {}
    for user_id, session in raw.items():
        if not isinstance(session, dict):
            continue
        messages = session.get("messages", [])
        if not isinstance(messages, list):
            messages = []
        cnt = normalize_int(session.get("cnt"), 0)
        sessions[str(user_id)] = {
            "cnt": cnt,
            "send": normalize_int(session.get("send", session.get("sent")), cnt),
            "get": normalize_int(session.get("get", session.get("received")), cnt),
            "messages": messages,
        }
    return sessions


def resolve_database_path(raw: str | None) -> Path:
    if raw is None:
        return Config().database_path
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="从旧版 jsons 目录迁移运行态数据到当前 SQLite 存储。",
    )
    parser.add_argument(
        "-s",
        "--source",
        default=str(DEFAULT_LEGACY_JSON_DIR),
        help=f"旧 jsons 目录，默认：{DEFAULT_LEGACY_JSON_DIR}",
    )
    parser.add_argument(
        "-d",
        "--database",
        default=None,
        help="目标 SQLite 数据库；默认读取当前 config.ini 的 Storage.database。",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只读取旧数据并输出将迁移的项目，不写入 SQLite。",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="遇到目标中已存在的同名记录时，用旧 JSON 数据覆盖；默认跳过已有记录。",
    )
    parser.add_argument(
        "--include-resources",
        action="store_true",
        help="同时复制旧 jsons 中的 html/txt/json 资源文件到对应插件 resources 目录。",
    )
    return parser


def print_report(migrator: LegacyJsonMigrator, rows: list[MigrationRow]) -> None:
    action_label = "待导入" if migrator.dry_run else "已导入"
    print(f"源目录: {migrator.source_dir}")
    print(f"目标数据库: {migrator.database_path}")
    print(f"模式: {'dry-run' if migrator.dry_run else 'write'}; overwrite={migrator.overwrite}; resources={migrator.include_resources}")
    print()
    print(f"{'项目':<34} {'源':>6} {action_label:>8} {'跳过':>8}  备注")
    print("-" * 78)
    total_source = 0
    total_imported = 0
    total_skipped = 0
    for row in rows:
        total_source += row.source
        total_imported += row.imported
        total_skipped += row.skipped
        note = row.note
        if row.missing:
            note = f"缺少 {note}".strip()
        print(f"{row.name:<34} {row.source:>6} {row.imported:>8} {row.skipped:>8}  {note}")
    print("-" * 78)
    print(f"{'合计':<34} {total_source:>6} {total_imported:>8} {total_skipped:>8}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    source_dir = Path(args.source)
    if not source_dir.exists() or not source_dir.is_dir():
        parser.error(f"源目录不存在或不是目录：{source_dir}")

    database_path = resolve_database_path(args.database)
    migrator = LegacyJsonMigrator(
        source_dir=source_dir,
        database_path=database_path,
        dry_run=args.dry_run,
        overwrite=args.overwrite,
        include_resources=args.include_resources,
    )
    rows = migrator.run()
    print_report(migrator, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
