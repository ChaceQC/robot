from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from robot_core.application.factory import BotServiceFactory
from robot_core.configuration.config import Config
from robot_core.configuration.store import ConfigStore
from robot_core.foundation.paths import PLUGIN_DIR
from robot_core.plugins.discovery.manifest import PluginManifestReader
from robot_core.plugins.discovery.service import PluginDiscoveryService
from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.actions.controllers.tables.registry.registry import TableActionRegistry


class ArchitectureA05PluginAdminTests(unittest.TestCase):
    def test_terminal_requests_survive_startup_and_show_runtime_results(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        factory = BotServiceFactory(Config(ConfigStore(root / "absent.ini", environ={
            "ROBOT_STORAGE_DATABASE": str(root / "plugins.db"),
            "ROBOT_PLUGINS_DIRECTORY": str(PLUGIN_DIR),
        })))
        spec = PluginManifestReader().read(PLUGIN_DIR / "core_permissions")
        self.enterContext(patch.object(PluginDiscoveryService, "discover", return_value=([spec], [])))

        storage = factory.open_storage()
        self.addCleanup(storage.close)
        db = DbManager(storage, plugin_dir=PLUGIN_DIR)
        actions = TableActionRegistry(db)

        def plugin_row():
            return next(row for row in db.list_rows("plugin_state") if row["name"] == spec.name)

        def menu_row():
            return next(
                row for row in db.list_rows("plugin_features")
                if (row["plugin_name"], row["feature_name"]) == (spec.name, "permission_menu")
            )

        actions.plugin_state.toggle(plugin_row())
        actions.plugin_state.reload(plugin_row())
        actions.plugin_features.toggle(menu_row())
        requested = plugin_row()
        self.assertFalse(requested["enabled"])
        self.assertTrue(requested["reload_requested"])
        self.assertEqual(requested["last_status"], "unknown")

        bot = factory.create_bot()
        self.addCleanup(bot.shutdown)
        manager = bot.load_plugins()
        self.assertEqual(manager.loaded, [])
        self.assertEqual(plugin_row()["last_status"], "disabled")
        self.assertTrue(plugin_row()["reload_requested"])

        actions.plugin_state.toggle(plugin_row())
        self.assertTrue(plugin_row()["enabled"])
        self.assertEqual(plugin_row()["last_status"], "disabled")
        manager.sync_runtime()
        self.assertEqual([plugin.name for plugin in manager.loaded], [spec.name])
        self.assertFalse(plugin_row()["reload_requested"])
        self.assertEqual(plugin_row()["last_status"], "loaded")
        self.assertEqual(menu_row()["last_status"], "disabled")
        self.assertNotIn("permission_menu", [entry.feature for entry in bot.command_router.entries])

        actions.plugin_features.toggle(menu_row())
        self.assertTrue(plugin_row()["reload_requested"])
        self.assertEqual(menu_row()["last_status"], "disabled")
        manager.sync_runtime()
        self.assertFalse(plugin_row()["reload_requested"])
        self.assertEqual(menu_row()["last_status"], "loaded")
        self.assertIn("permission_menu", [entry.feature for entry in bot.command_router.entries])
