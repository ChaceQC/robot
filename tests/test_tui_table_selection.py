from __future__ import annotations

import unittest
from typing import Any

from robot_terminal.tui_core.app.refresh_coordinator.table_flow.updates import (
    TableRefreshStateUpdater,
)
from robot_terminal.tui_core.tables.renderer.business import BusinessTableRenderer


class _FakeTablePresenter:
    @staticmethod
    def columns_for(_table_name: str, _rows: list[dict[str, Any]]) -> list[str]:
        return ["name", "enabled"]

    @staticmethod
    def row_cells(
        _table_name: str,
        row: dict[str, Any],
        columns: list[str],
    ) -> list[Any]:
        return [row.get(column) for column in columns]


class _FakeDataTable:
    def __init__(self) -> None:
        self.cursor_row = 0
        self.cursor_column = 0
        self.columns: list[str] = []
        self.rows: list[tuple[Any, ...]] = []

    def clear(self, *, columns: bool = False) -> None:
        self.rows.clear()
        if columns:
            self.columns.clear()
        self.cursor_row = 0
        self.cursor_column = 0

    def add_column(self, _label: str, *, key: str) -> None:
        self.columns.append(key)

    def add_row(self, *cells: Any, key: str) -> None:
        del key
        self.rows.append(cells)

    def move_cursor(
        self,
        *,
        row: int,
        column: int,
        animate: bool,
    ) -> None:
        del animate
        self.cursor_row = row
        self.cursor_column = column


def _rows(size: int, *, enabled_index: int | None = None) -> list[dict[str, Any]]:
    return [
        {
            "name": f"plugin_{index}",
            "enabled": index == enabled_index,
        }
        for index in range(size)
    ]


class BusinessTableRendererSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = _FakeDataTable()
        self.renderer = BusinessTableRenderer(_FakeTablePresenter())

    def test_same_plugin_table_refresh_preserves_cursor(self) -> None:
        self.renderer.render(self.data, "plugin_state", _rows(6))
        self.data.cursor_row = 4
        self.data.cursor_column = 1

        self.renderer.render(self.data, "plugin_state", _rows(6, enabled_index=4))

        self.assertEqual(self.data.cursor_row, 4)
        self.assertEqual(self.data.cursor_column, 1)

    def test_same_feature_table_refresh_preserves_cursor(self) -> None:
        self.renderer.render(self.data, "plugin_features", _rows(8))
        self.data.cursor_row = 5

        self.renderer.render(self.data, "plugin_features", _rows(8, enabled_index=5))

        self.assertEqual(self.data.cursor_row, 5)

    def test_switching_tables_starts_from_first_row(self) -> None:
        self.renderer.render(self.data, "plugin_state", _rows(6))
        self.data.cursor_row = 4

        self.renderer.render(self.data, "plugin_features", _rows(6))

        self.assertEqual(self.data.cursor_row, 0)

    def test_refresh_clamps_cursor_when_rows_shrink(self) -> None:
        self.renderer.render(self.data, "plugin_state", _rows(6))
        self.data.cursor_row = 5

        self.renderer.render(self.data, "plugin_state", _rows(3))

        self.assertEqual(self.data.cursor_row, 2)


class TableRefreshStateUpdaterTests(unittest.TestCase):
    def test_detail_tracks_preserved_cursor(self) -> None:
        updated_rows: list[list[dict[str, Any]]] = []
        detail_indices: list[int | None] = []
        updater = TableRefreshStateUpdater(
            rows_updater=updated_rows.append,
            detail_updater=detail_indices.append,
        )
        rows = _rows(5)

        updater.apply(rows, selected_index=3)

        self.assertEqual(updated_rows, [rows])
        self.assertEqual(detail_indices, [3])


if __name__ == "__main__":
    unittest.main()
