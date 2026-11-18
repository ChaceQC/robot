from __future__ import annotations


class NavigationCycle:
    """导航列表循环策略。"""

    @staticmethod
    def next_item(items: list[str], current: str) -> str:
        if not items:
            return current
        index = items.index(current) if current in items else 0
        return items[(index + 1) % len(items)]
