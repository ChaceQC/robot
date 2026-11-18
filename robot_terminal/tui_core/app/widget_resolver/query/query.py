from __future__ import annotations

from collections.abc import Callable
from typing import Any


WidgetQuery = Callable[[str, type[Any]], Any]
