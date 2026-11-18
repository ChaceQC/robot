from __future__ import annotations

from collections.abc import Iterable

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label


class TableRowFormScreen(ModalScreen[dict[str, str] | None]):
    """业务表新增/编辑表单。"""

    BINDINGS = [
        Binding("ctrl+s", "submit", "保存"),
        Binding("escape", "cancel", "取消"),
    ]

    CSS = """
    TableRowFormScreen {
        align: center middle;
    }

    #crud-dialog {
        width: 72;
        height: 80%;
        max-height: 32;
        border: heavy #ffa500;
        background: #101510;
        padding: 1;
    }

    #crud-title {
        height: 1;
        color: #7fff00;
        text-style: bold;
    }

    #crud-help {
        height: 1;
        color: #cccccc;
    }

    #crud-fields {
        height: 1fr;
        margin-top: 1;
    }

    .crud-field-label {
        color: #66d9ef;
        margin-top: 1;
    }

    #crud-buttons {
        height: 3;
        margin-top: 1;
        align-horizontal: right;
    }
    """

    def __init__(
        self,
        *,
        title: str,
        fields: Iterable[str],
        values: dict[str, str],
    ) -> None:
        super().__init__()
        self.form_title = title
        self.fields = list(fields)
        self.values = values

    def compose(self) -> ComposeResult:
        with Vertical(id="crud-dialog"):
            yield Label(self.form_title, id="crud-title")
            yield Label("填写后按 Ctrl+S 保存，Esc 取消；JSON/BLOB 字段可输入 JSON。", id="crud-help")
            with VerticalScroll(id="crud-fields"):
                for field in self.fields:
                    yield Label(field, classes="crud-field-label")
                    yield Input(value=self.values.get(field, ""), name=field)
            with Horizontal(id="crud-buttons"):
                yield Button("保存", id="save", variant="success")
                yield Button("取消", id="cancel")

    def on_mount(self) -> None:
        inputs = list(self.query(Input))
        if inputs:
            inputs[0].focus()

    def action_submit(self) -> None:
        self.dismiss({str(input_widget.name): input_widget.value for input_widget in self.query(Input)})

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            self.action_submit()
        elif event.button.id == "cancel":
            self.action_cancel()
