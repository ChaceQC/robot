from __future__ import annotations

import json
import random
import re
import sqlite3
import threading
import time
from collections.abc import Iterable
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from robot_core.foundation.paths import DATA_DIR


BASE_URL = "https://ac.nowcoder.com"
LIST_URL = f"{BASE_URL}/acm/problem/list?sourceTagId=0&order=id&asc=false"
LIST_JSON_URL = f"{BASE_URL}/acm/problem/list/json"
DETAIL_URL = f"{BASE_URL}/acm/problem/{{problem_id}}"
CACHE_DIR = DATA_DIR / "nowcoder"
DB_PATH = CACHE_DIR / "nowcoder.sqlite3"
LEGACY_CACHE_PATH = CACHE_DIR / "problem_list.json"
CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
PAGE_SIZE = 50
MAX_WORKERS = 3
REQUEST_TIMEOUT = 30
PAGE_RETRIES = 5
SERIAL_RETRY_PASSES = 2


@dataclass(frozen=True, slots=True)
class ProblemSummary:
    problem_id: str
    show_id: str
    name: str


@dataclass(frozen=True, slots=True)
class ProblemDetail:
    problem_id: str
    show_id: str
    title: str
    url: str


class NowcoderClient:
    _refresh_lock = threading.Lock()

    def __init__(
        self,
        *,
        db_path: Path | None = None,
        legacy_cache_path: Path | None = None,
        cache_path: Path | None = None,
        logger: Any | None = None,
    ) -> None:
        effective_db_path = db_path or DB_PATH
        effective_legacy_cache_path = legacy_cache_path or LEGACY_CACHE_PATH
        if cache_path is not None:
            if cache_path.suffix.lower() == ".sqlite3":
                effective_db_path = cache_path
            else:
                effective_legacy_cache_path = cache_path
                if db_path is None:
                    effective_db_path = cache_path.with_name("nowcoder.sqlite3")
        self.db_path = effective_db_path
        self.cache_path = effective_db_path
        self.legacy_cache_path = effective_legacy_cache_path
        self.logger = logger

    def has_cache(self) -> bool:
        cached = self._read_cache()
        return bool(cached and cached["problems"])

    def random_problem(self, *, force_refresh: bool = False) -> ProblemSummary:
        problems = self.problem_list(force_refresh=force_refresh)
        if not problems:
            raise RuntimeError("牛客题库缓存为空")
        return random.choice(problems)

    def problem_list(self, *, force_refresh: bool = False) -> list[ProblemSummary]:
        cached = None if force_refresh else self._read_cache()
        if cached and not self._is_expired(cached["fetched_at"]):
            return cached["problems"]

        acquired = self._refresh_lock.acquire(blocking=False)
        if not acquired:
            with self._refresh_lock:
                cached_after_wait = self._read_cache()
                if cached_after_wait and cached_after_wait["problems"]:
                    return cached_after_wait["problems"]
                stale = cached or cached_after_wait
                if stale and stale["problems"]:
                    return stale["problems"]
                raise RuntimeError("牛客题库正在刷新，但刷新后缓存仍为空")

        try:
            cached_after_wait = self._read_cache()
            if cached_after_wait:
                if not force_refresh and not self._is_expired(cached_after_wait["fetched_at"]):
                    return cached_after_wait["problems"]

            try:
                problems = self._fetch_all_problems()
                self._write_cache(problems)
                return problems
            except Exception:
                stale = cached_after_wait or cached or self._read_cache()
                if stale and stale["problems"]:
                    self._warning("牛客题库刷新失败，使用旧缓存", exc_info=True)
                    return stale["problems"]
                raise
        finally:
            self._refresh_lock.release()

    def fetch_problem_detail(self, problem: ProblemSummary | str) -> ProblemDetail:
        summary = problem if isinstance(problem, ProblemSummary) else ProblemSummary(str(problem), f"NC{problem}", "")
        url = DETAIL_URL.format(problem_id=summary.problem_id)
        resp = self._request_with_retries(url, headers=self._headers(), timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        page_title = soup.title.get_text(strip=True) if soup.title else ""
        if "页面找不到" in page_title:
            raise RuntimeError(f"牛客题目不存在：{summary.problem_id}")
        if not soup.select_one(".terminal-topic"):
            raise RuntimeError(f"牛客题目不可访问：{summary.problem_id}")

        title_node = soup.select_one(".terminal-topic-title") or soup.select_one(".question-title")
        title = title_node.get_text(" ", strip=True) if title_node else page_title
        title = re.sub(r"\s+", " ", title).strip() or summary.name or summary.problem_id

        text = soup.get_text("\n", strip=True)
        show_id_match = re.search(r"题号：\s*([A-Za-z]+\d+)", text)
        show_id = show_id_match.group(1) if show_id_match else summary.show_id

        return ProblemDetail(problem_id=summary.problem_id, show_id=show_id, title=title, url=url)

    def _fetch_all_problems(self) -> list[ProblemSummary]:
        first_page = self._fetch_problem_page(1)
        page_info = first_page.get("pageInfo") if isinstance(first_page, dict) else {}
        page_count = int(page_info.get("pageCount") or 1)
        all_items = self._parse_problem_sets(first_page)

        if page_count > 1:
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                future_to_page = {
                    executor.submit(self._fetch_problem_page, page): page
                    for page in range(2, page_count + 1)
                }
                failed_pages: list[tuple[int, Exception]] = []
                for future in as_completed(future_to_page):
                    page = future_to_page[future]
                    try:
                        all_items.extend(self._parse_problem_sets(future.result()))
                    except Exception as exc:
                        failed_pages.append((page, exc))
                        self._warning(f"牛客题库第 {page} 页抓取失败，将串行重试：{exc}")

            for _ in range(SERIAL_RETRY_PASSES):
                if not failed_pages:
                    break
                failed_pages = self._retry_failed_pages(failed_pages, all_items)

            if failed_pages:
                failed_text = "、".join(str(page) for page, _ in failed_pages[:8])
                if len(failed_pages) > 8:
                    failed_text += f" 等 {len(failed_pages)} 页"
                first_error = failed_pages[0][1]
                raise RuntimeError(f"牛客题库页抓取失败：{failed_text}；最后错误：{first_error}") from first_error

        unique: dict[str, ProblemSummary] = {}
        for item in all_items:
            unique[item.problem_id] = item
        return sorted(unique.values(), key=lambda item: int(item.problem_id), reverse=True)

    def _retry_failed_pages(
        self,
        failed_pages: Iterable[tuple[int, Exception]],
        all_items: list[ProblemSummary],
    ) -> list[tuple[int, Exception]]:
        still_failed: list[tuple[int, Exception]] = []
        for page, old_exc in sorted(failed_pages, key=lambda item: item[0]):
            try:
                time.sleep(0.4)
                all_items.extend(self._parse_problem_sets(self._fetch_problem_page(page, retries=PAGE_RETRIES + 3)))
            except Exception as exc:
                self._warning(f"牛客题库第 {page} 页串行重试失败：{exc}")
                still_failed.append((page, exc or old_exc))
        return still_failed

    def _fetch_problem_page(self, page: int, *, retries: int = PAGE_RETRIES) -> dict[str, Any]:
        params = {
            "keyword": "",
            "tagId": "",
            "platformTagId": "0",
            "sourceTagId": "0",
            "difficulty": "0",
            "status": "all",
            "order": "id",
            "asc": "false",
            "pageSize": str(PAGE_SIZE),
            "page": str(page),
        }
        headers = self._headers()
        headers["Referer"] = LIST_URL
        resp = self._request_with_retries(
            LIST_JSON_URL,
            headers=headers,
            params=params,
            timeout=REQUEST_TIMEOUT,
            retries=retries,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") != 0:
            raise RuntimeError(payload.get("msg") or f"牛客题库接口返回异常：{payload!r}")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise RuntimeError("牛客题库接口缺少 data")
        return data

    def _request_with_retries(
        self,
        url: str,
        *,
        headers: dict[str, str],
        params: dict[str, str] | None = None,
        timeout: int | float = REQUEST_TIMEOUT,
        retries: int = PAGE_RETRIES,
    ) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                resp = requests.get(url, headers=headers, params=params, timeout=timeout)
                if resp.status_code in {429, 500, 502, 503, 504}:
                    raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                return resp
            except (requests.RequestException, ConnectionAbortedError, ConnectionResetError) as exc:
                last_error = exc
                if attempt >= retries:
                    break
                delay = min(8.0, 0.8 * attempt) + random.uniform(0.0, 0.35)
                time.sleep(delay)
        assert last_error is not None
        raise last_error

    @staticmethod
    def _parse_problem_sets(page_data: dict[str, Any]) -> list[ProblemSummary]:
        result: list[ProblemSummary] = []
        problem_sets = page_data.get("problemSets") or []
        for item in problem_sets:
            if not isinstance(item, dict):
                continue
            problem_id = str(item.get("problemId") or "").strip()
            if not problem_id:
                continue
            show_id = str(item.get("showId") or f"NC{problem_id}").strip()
            name = str(item.get("name") or "").strip()
            result.append(ProblemSummary(problem_id=problem_id, show_id=show_id, name=name))
        return result

    def _read_cache(self) -> dict[str, Any] | None:
        self._try_import_legacy_cache()
        if not self.db_path.exists():
            return None
        try:
            with closing(self._connect()) as conn:
                meta = {
                    str(row["key"]): str(row["value"])
                    for row in conn.execute("SELECT key, value FROM nowcoder_meta")
                }
                rows = conn.execute(
                    """
                    SELECT problem_id, show_id, name
                    FROM nowcoder_problems
                    ORDER BY CAST(problem_id AS INTEGER) DESC
                    """
                ).fetchall()
            problems = [
                ProblemSummary(
                    problem_id=str(row["problem_id"]),
                    show_id=str(row["show_id"] or f"NC{row['problem_id']}"),
                    name=str(row["name"] or ""),
                )
                for row in rows
                if row["problem_id"]
            ]
            if not problems:
                return None
            return {"fetched_at": float(meta.get("fetched_at") or 0), "problems": problems}
        except Exception:
            self._warning("牛客题库数据库读取失败，将重新抓取", exc_info=True)
            return None

    def _write_cache(self, problems: list[ProblemSummary]) -> None:
        now = time.time()
        with closing(self._connect()) as conn:
            conn.execute("DELETE FROM nowcoder_problems")
            conn.executemany(
                """
                INSERT OR REPLACE INTO nowcoder_problems(problem_id, show_id, name, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                [(item.problem_id, item.show_id, item.name, now) for item in problems],
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO nowcoder_meta(key, value)
                VALUES (?, ?)
                """,
                [
                    ("source", LIST_URL),
                    ("fetched_at", str(now)),
                    ("count", str(len(problems))),
                ],
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        self._init_db(conn)
        return conn

    @staticmethod
    def _init_db(conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS nowcoder_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS nowcoder_problems (
                problem_id TEXT PRIMARY KEY,
                show_id TEXT NOT NULL,
                name TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_nowcoder_problems_numeric_id
            ON nowcoder_problems(CAST(problem_id AS INTEGER))
            """
        )
        conn.commit()

    def _try_import_legacy_cache(self) -> None:
        if self.db_path.exists() or not self.legacy_cache_path.exists():
            return
        try:
            payload = json.loads(self.legacy_cache_path.read_text(encoding="utf-8"))
            problems = [
                ProblemSummary(
                    problem_id=str(item["problem_id"]),
                    show_id=str(item.get("show_id") or f"NC{item['problem_id']}"),
                    name=str(item.get("name") or ""),
                )
                for item in payload.get("problems", [])
                if isinstance(item, dict) and item.get("problem_id")
            ]
            if not problems:
                return
            fetched_at = float(payload.get("fetched_at") or time.time())
            self._write_cache_with_timestamp(problems, fetched_at)
            self.legacy_cache_path.unlink(missing_ok=True)
        except Exception:
            self._warning("牛客题库旧 JSON 缓存迁移失败，将重新抓取", exc_info=True)

    def _write_cache_with_timestamp(self, problems: list[ProblemSummary], fetched_at: float) -> None:
        self._write_cache(problems)
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO nowcoder_meta(key, value) VALUES (?, ?)",
                ("fetched_at", str(fetched_at)),
            )
            conn.commit()

    @staticmethod
    def _is_expired(fetched_at: float) -> bool:
        return time.time() - fetched_at > CACHE_TTL_SECONDS

    @staticmethod
    def _headers() -> dict[str, str]:
        return {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "close",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 Edg/126.0"
            ),
        }

    def _warning(self, message: str, **kwargs: Any) -> None:
        if self.logger:
            self.logger.warning(message, **kwargs)
