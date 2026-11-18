from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any


RankingUser = dict[str, Any]


@dataclass(frozen=True, slots=True)
class RankingPageModel:
    title_prefix: str
    date_badge: str
    podium_users: list[RankingUser | None]
    rest_users: list[RankingUser]
    total_messages: int
    total_users: int
    total_ranked: int


def resolve_title_prefix(date_str: str) -> str:
    if date_str == datetime.now().strftime("%Y-%m-%d"):
        return "今日"
    if date_str == (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"):
        return "昨日"
    return date_str


def build_ranking_page_model(
    data: list[RankingUser],
    *,
    total_messages: int,
    total_users: int,
    date_str: str,
) -> RankingPageModel:
    top_three: list[RankingUser | None] = list(data[:3])
    rest_users = list(data[3:])

    while len(top_three) < 3:
        top_three.append(None)

    return RankingPageModel(
        title_prefix=resolve_title_prefix(date_str),
        date_badge=datetime.now().strftime("%Y.%m.%d"),
        podium_users=[top_three[1], top_three[0], top_three[2]],
        rest_users=rest_users,
        total_messages=total_messages,
        total_users=total_users,
        total_ranked=len(data),
    )
