from __future__ import annotations

from pathlib import Path

from robot_core.foundation.paths import PLUGIN_DIR
from robot_terminal.services.plugin_metadata.feature_ast import PluginFeatureAstReader
from robot_terminal.services.plugin_metadata.manifest import PluginManifestReader


class PluginMetadataScanner:
    """扫描插件目录中用于 TUI 展示的元数据。"""

    def __init__(
        self,
        plugin_dir: Path = PLUGIN_DIR,
        *,
        manifest_reader: PluginManifestReader | None = None,
        feature_reader: PluginFeatureAstReader | None = None,
    ) -> None:
        self.plugin_dir = plugin_dir
        self.manifest_reader = manifest_reader or PluginManifestReader(plugin_dir)
        self.feature_reader = feature_reader or PluginFeatureAstReader()

    def current_plugin_metadata(self) -> dict[str, dict[str, str]]:
        metadata: dict[str, dict[str, str]] = {}
        for root, manifest, plugin_name in self._plugin_contexts():
            metadata[plugin_name] = self.manifest_reader.plugin_metadata(root, manifest)
        return metadata

    def current_plugin_feature_metadata(self) -> dict[tuple[str, str], dict[str, str]]:
        metadata: dict[tuple[str, str], dict[str, str]] = {}
        contexts = self._plugin_contexts()
        plugin_metadata = {
            plugin_name: self.manifest_reader.plugin_metadata(root, manifest) for root, manifest, plugin_name in contexts
        }
        for root, manifest, plugin_name in contexts:
            feature_manifest = self.manifest_reader.feature_manifest(manifest)
            for feature_file in self.feature_reader.iter_feature_files(root):
                info = self.feature_reader.read_feature_info(feature_file)
                if info is None:
                    continue
                feature_name = self.feature_reader.feature_name(feature_file, info)
                manifest_info = feature_manifest.get(feature_name, {})
                if not isinstance(manifest_info, dict):
                    manifest_info = {}
                metadata[(plugin_name, feature_name)] = self._feature_metadata(
                    plugin_metadata=plugin_metadata,
                    plugin_name=plugin_name,
                    feature_name=feature_name,
                    info=info,
                    manifest_info=manifest_info,
                )
        return metadata

    def _plugin_contexts(self) -> list[tuple[Path, dict[str, object], str]]:
        contexts: list[tuple[Path, dict[str, object], str]] = []
        for root in self.manifest_reader.plugin_roots():
            manifest = self.manifest_reader.read_for_root(root)
            plugin_name = self.manifest_reader.plugin_name(root, manifest)
            contexts.append((root, manifest, plugin_name))
        return contexts

    @staticmethod
    def _feature_metadata(
        *,
        plugin_metadata: dict[str, dict[str, str]],
        plugin_name: str,
        feature_name: str,
        info: dict[str, str],
        manifest_info: dict[str, object],
    ) -> dict[str, str]:
        trigger = str(manifest_info.get("trigger") or info.get("trigger") or "")
        display_name = str(manifest_info.get("display_name") or info.get("display_name") or trigger or feature_name)
        description = str(manifest_info.get("description") or info.get("description") or "")
        return {
            "plugin_name": plugin_name,
            "plugin_display_name": plugin_metadata.get(plugin_name, {}).get("display_name", plugin_name),
            "feature_name": feature_name,
            "display_name": display_name,
            "description": description,
            "trigger": trigger,
            "permission": str(manifest_info.get("permission") or info.get("permission") or ""),
            "cmd_type": str(manifest_info.get("cmd_type") or info.get("cmd_type") or ""),
        }
