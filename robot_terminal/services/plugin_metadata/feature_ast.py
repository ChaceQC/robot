from __future__ import annotations

import ast
from pathlib import Path


class PluginFeatureAstReader:
    """从 Python AST 中提取插件小功能展示信息。"""

    skipped_names = {"__init__.py", "base.py"}

    def iter_feature_files(self, root: Path) -> list[Path]:
        return [
            path
            for path in sorted(root.rglob("*.py"))
            if path.name not in self.skipped_names and "__pycache__" not in path.parts
        ]

    def read_feature_info(self, path: Path) -> dict[str, str] | None:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        class_info = self._class_feature_info(tree)
        has_module_register = any(isinstance(node, ast.FunctionDef) and node.name in {"register", "setup"} for node in tree.body)
        if not has_module_register and not class_info:
            return None

        info: dict[str, str] = dict(class_info)
        doc = ast.get_docstring(tree)
        if doc and "description" not in info:
            info["description"] = doc.strip()

        command_call = self._first_command_call(tree)
        if command_call is None:
            return info if "description" in info else None

        self._read_positional_arguments(command_call, info)
        self._read_keyword_arguments(command_call, info)
        return info if "handler" in info or "trigger" in info or "feature" in info else None

    def feature_name(self, path: Path, info: dict[str, str]) -> str:
        if info.get("feature"):
            return self.normalize_name(str(info["feature"]))
        if path.name == "main.py":
            return self.normalize_name(str(info.get("handler") or path.stem))
        return self.normalize_name(path.stem)

    @staticmethod
    def normalize_name(name: str) -> str:
        return name.strip().replace("-", "_")

    @staticmethod
    def _first_command_call(tree: ast.AST) -> ast.Call | None:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Attribute) and node.func.attr == "command":
                return node
        return None

    @staticmethod
    def _class_feature_info(tree: ast.AST) -> dict[str, str]:
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            has_register = any(isinstance(item, ast.FunctionDef) and item.name == "register" for item in node.body)
            if not has_register:
                continue
            info: dict[str, str] = {}
            for item in node.body:
                if isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name) and target.id in {"feature_name", "display_name", "description"}:
                            info[PluginFeatureAstReader._class_info_key(target.id)] = PluginFeatureAstReader.expr_to_label(item.value)
                elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    if item.target.id in {"feature_name", "display_name", "description"} and item.value is not None:
                        info[PluginFeatureAstReader._class_info_key(item.target.id)] = PluginFeatureAstReader.expr_to_label(item.value)
            if info:
                return info
        return {}

    @staticmethod
    def _class_info_key(name: str) -> str:
        return "feature" if name == "feature_name" else name

    def _read_positional_arguments(self, call: ast.Call, info: dict[str, str]) -> None:
        if self._is_self_command_call(call):
            if len(call.args) >= 1:
                info["trigger"] = self.expr_to_label(call.args[0])
            if len(call.args) >= 2:
                info["handler"] = self.expr_to_label(call.args[1])
            if len(call.args) >= 3:
                info["permission"] = self.expr_to_label(call.args[2]).removeprefix("self.context.Permission.")
            return
        if len(call.args) >= 1:
            info["cmd_type"] = self.expr_to_label(call.args[0])
        if len(call.args) >= 2:
            info["handler"] = self.expr_to_label(call.args[1])
        if len(call.args) >= 3:
            info["trigger"] = self.expr_to_label(call.args[2])
        if len(call.args) >= 4:
            info["permission"] = self.expr_to_label(call.args[3]).removeprefix("context.Permission.")

    @staticmethod
    def _is_self_command_call(call: ast.Call) -> bool:
        return (
            isinstance(call.func, ast.Attribute)
            and call.func.attr == "command"
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == "self"
        )

    def _read_keyword_arguments(self, call: ast.Call, info: dict[str, str]) -> None:
        for keyword in call.keywords:
            if keyword.arg in {"feature", "display_name", "description"}:
                info[keyword.arg] = self.expr_to_label(keyword.value)

    @staticmethod
    def expr_to_label(node: ast.AST) -> str:
        if isinstance(node, ast.Constant):
            return "" if node.value is None else str(node.value)
        try:
            return ast.unparse(node)
        except Exception:
            return ""
