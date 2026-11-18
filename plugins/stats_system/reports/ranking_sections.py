from __future__ import annotations

from plugins.stats_system.reports.ranking_models import RankingPageModel, RankingUser


PODIUM_RANKS = [2, 1, 3]


def avatar_src(user: RankingUser | None) -> str:
    if not user:
        return "https://ui-avatars.com/api/?name=Empty&background=random"
    if user.get("avatar_base64"):
        return f"data:image/png;base64,{user['avatar_base64']}"
    return user.get("avatar_url", "")


def render_podium(model: RankingPageModel) -> str:
    blocks: list[str] = []
    for index, user in enumerate(model.podium_users):
        rank = PODIUM_RANKS[index]

        if user:
            nickname = user["nickname"]
            count = user["message_count"]
        else:
            nickname = "虚位以待"
            count = 0

        crown_emoji = "👑" if rank == 1 else ("🥈" if rank == 2 else "🥉")
        blocks.append(
            f"""
                    <div class="podium-item rank-{rank}">
                        <div class="avatar-box">
                            <img class="avatar" src="{avatar_src(user)}">
                            <div class="crown-badge">{crown_emoji}</div>
                        </div>
                        <div class="podium-block">
                            <div class="user-name">{nickname}</div>
                            <div class="msg-count">{count} 消息</div>
                            <div class="rank-watermark">{rank}</div>
                        </div>
                    </div>
            """
        )
    return "".join(blocks)


def render_rank_list(model: RankingPageModel) -> str:
    blocks: list[str] = []
    for index, user in enumerate(model.rest_users):
        real_rank = index + 4
        blocks.append(
            f"""
                    <div class="list-item">
                        <div class="list-rank">{real_rank}</div>
                        <img class="list-avatar" src="{avatar_src(user)}">
                        <div class="list-info">
                            <div class="list-name">{user['nickname']}</div>
                            <div class="list-bar-container">
                                <div class="list-percent-bar" style="width: {user['percentage']}%;"></div>
                            </div>
                        </div>
                        <div class="list-stats">
                            <div class="list-count">{user['message_count']}<small>msg</small></div>
                        </div>
                    </div>
            """
        )
    return "".join(blocks)


def render_footer(model: RankingPageModel) -> str:
    return f"""
                <div class="footer">
                    <div class="footer-card">
                        <div class="footer-value">{model.total_messages}</div>
                        <div class="footer-label">总计消息</div>
                    </div>
                    <div class="footer-card">
                        <div class="footer-value">{model.total_users}</div>
                        <div class="footer-label">参与人数</div>
                    </div>
                    <div class="footer-card">
                        <div class="footer-value">{model.total_ranked}</div>
                        <div class="footer-label">上榜人数</div>
                    </div>
                </div>
    """


def render_ranking_page(model: RankingPageModel, style: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{model.title_prefix}发言排行</title>
        <style>
{style}
        </style>
    </head>
    <body>
        <div class="background-blob blob-1"></div>
        <div class="background-blob blob-2"></div>
        <div class="background-blob blob-3"></div>

        <div class="container">
            <div class="content-wrapper">
                <div class="header">
                    <div class="subtitle">Daily Activity Ranking</div>
                    <h1>{model.title_prefix}群龙王排行榜</h1>
                    <div class="date-badge">{model.date_badge}</div>
                </div>

                <!-- Podium -->
                <div class="podium-container">
{render_podium(model)}
                </div>

                <!-- List Section -->
                <div class="list-container">
{render_rank_list(model)}
                </div>

{render_footer(model)}
            </div>
        </div>
    </body>
    </html>
    """
