from __future__ import annotations

import atexit
import ctypes
import os
import subprocess
from typing import Any

from selenium.webdriver.common.by import By


EDGE_ARGUMENTS = (
    "--headless=new",
    "--window-position=-32000,-32000",
    "--window-size=1,1",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-sync",
    "--metrics-recording-only",
    "--disable-default-apps",
    "--mute-audio",
    "--no-first-run",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--memory-pressure-off",
    "--disable-accelerated-2d-canvas",
)


class Selenium:
    """Selenium Edge 截图驱动。"""

    def __init__(self) -> None:
        from selenium import webdriver
        from selenium.webdriver.edge.options import Options
        from selenium.webdriver.edge.service import Service

        edge_options = Options()
        for argument in EDGE_ARGUMENTS:
            edge_options.add_argument(argument)
        edge_options.add_experimental_option("excludeSwitches", ["enable-logging"])
        edge_options.add_experimental_option("useAutomationExtension", False)

        service = Service(log_output=os.devnull)
        if os.name == "nt":
            service.creation_flags = subprocess.CREATE_NO_WINDOW

        self._driver = webdriver.Edge(options=edge_options, service=service)
        self.hide_windows()

    def quit(self) -> None:
        self._driver.quit()

    @property
    def driver(self):
        return self._driver

    def hide_windows(self) -> None:
        """隐藏并移走 WebDriver 进程窗口，避免 Windows/Edge 残留白框。"""

        if os.name != "nt":
            return
        pids = self._webdriver_process_ids()
        if pids:
            _hide_windows_for_pids(pids)

    def _webdriver_process_ids(self) -> set[int]:
        pids: set[int] = set()
        service_process = getattr(getattr(self._driver, "service", None), "process", None)
        service_pid = getattr(service_process, "pid", None)
        if service_pid:
            pids.add(int(service_pid))
            try:
                import psutil

                root = psutil.Process(int(service_pid))
                pids.update(child.pid for child in root.children(recursive=True))
            except Exception:
                pass
        return pids


def _hide_windows_for_pids(pids: set[int]) -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    enum_windows = user32.EnumWindows
    enum_windows.argtypes = [callback_type, ctypes.c_void_p]
    enum_windows.restype = ctypes.c_bool

    get_window_thread_process_id = user32.GetWindowThreadProcessId
    get_window_thread_process_id.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]

    show_window = user32.ShowWindow
    show_window.argtypes = [ctypes.c_void_p, ctypes.c_int]

    set_window_pos = user32.SetWindowPos
    set_window_pos.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]

    sw_hide = 0
    swp_hidewindow = 0x0080
    swp_noactivate = 0x0010
    swp_nozorder = 0x0004
    swp_flags = swp_hidewindow | swp_noactivate | swp_nozorder

    def callback(hwnd: int, _lparam: Any) -> bool:
        window_pid = ctypes.c_ulong()
        get_window_thread_process_id(hwnd, ctypes.byref(window_pid))
        if int(window_pid.value) in pids:
            show_window(hwnd, sw_hide)
            set_window_pos(hwnd, 0, -32000, -32000, 1, 1, swp_flags)
        return True

    enum_windows(callback_type(callback), 0)


selenium = Selenium()
atexit.register(selenium.quit)


def generate_image_with_selenium(html_path: str, output_path: str, width: int = 800, height: int = 9999) -> bool:
    """使用 selenium 生成图片。"""

    try:
        selenium.hide_windows()
        selenium.driver.get(f"file:///{os.path.abspath(html_path)}")
        selenium.driver.execute_script("document.body.style.overflow = 'hidden'")
        selenium.driver.set_window_size(width, height)
        selenium.hide_windows()

        element = selenium.driver.find_element(By.TAG_NAME, "body")
        element.screenshot(output_path)
        return True
    except Exception as e:
        print(f"使用selenium生成图片失败: {e}")
        return False
