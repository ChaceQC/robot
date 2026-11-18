from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from robot_core.persistence.storage import SQLiteStorage
from robot_core.security.policies import AccessListPolicy
from robot_terminal.services.table_service.crud import TerminalTableCrudService


class AllowBusinessTables:
    def ensure_business_table(self, table_name: str) -> None:
        return None


class PermissionCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.storage = SQLiteStorage(":memory:")

    def tearDown(self) -> None:
        self.storage.close()

    def test_repeated_permissions_reads_query_sqlite_once(self) -> None:
        repository = self.storage.repositories.permission
        with patch.object(repository, "list", wraps=repository.list) as list_permissions:
            self.assertEqual(self.storage.permissions("white_group"), set())
            self.assertEqual(self.storage.permissions("white_group"), set())

            self.assertEqual(list_permissions.call_count, 1)

    def test_permission_mutation_invalidates_cached_kind(self) -> None:
        self.assertEqual(self.storage.permissions("white_group"), set())

        self.storage.add_permission("white_group", "10001")

        self.assertEqual(self.storage.permissions("white_group"), {"10001"})

    def test_access_policy_uses_preloaded_permission_sets(self) -> None:
        self.storage.add_permission("white_group", "10001")
        self.storage.preload_permissions()
        repository = self.storage.repositories.permission
        policy = AccessListPolicy(
            self.storage,
            SimpleNamespace(owner_id="99999", using_black=True, using_white=True),
        )
        msg = SimpleNamespace(user_id="20002", group_id="10001")

        with patch.object(repository, "list", wraps=repository.list) as list_permissions:
            self.assertTrue(policy.decide(msg).allowed)
            self.assertTrue(policy.decide(msg).allowed)

            self.assertEqual(list_permissions.call_count, 0)

    def test_tui_crud_refreshes_permission_cache(self) -> None:
        self.assertEqual(self.storage.permissions("white_user"), set())
        crud = TerminalTableCrudService(
            storage=self.storage,
            schema=AllowBusinessTables(),
        )

        crud.insert_row(
            "permission_subjects",
            {"kind": "white_user", "subject_id": "20002"},
        )

        self.assertEqual(self.storage.permissions("white_user"), {"20002"})


if __name__ == "__main__":
    unittest.main()
