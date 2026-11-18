from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any

from robot_core.foundation.paths import FILES_DIR


DETAIL_URL = "https://ac.nowcoder.com/acm/problem/{problem_id}"
DEFAULT_WIDTH = 920
MIN_HEIGHT = 1200
MAX_HEIGHT = 14000


def capture_problem_screenshot(problem_id: str, *, logger: Any | None = None) -> Path:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = FILES_DIR / f"nowcoder_problem_{problem_id}_{int(time.time() * 1000)}.png"
    _capture_with_selenium(DETAIL_URL.format(problem_id=problem_id), raw_path, logger=logger)
    return _compress_if_large(raw_path, logger=logger)


def _capture_with_selenium(url: str, output_path: Path, *, logger: Any | None = None) -> None:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.edge.options import Options as EdgeOptions
    from selenium.webdriver.support import expected_conditions as ec
    from selenium.webdriver.support.ui import WebDriverWait

    options = EdgeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--hide-scrollbars")
    options.add_experimental_option("excludeSwitches", ["enable-logging"])

    driver = webdriver.Edge(options=options)
    try:
        driver.set_page_load_timeout(45)
        driver.set_window_size(DEFAULT_WIDTH, MIN_HEIGHT)
        driver.get(url)
        wait = WebDriverWait(driver, 25)
        wait.until(lambda item: item.execute_script("return document.readyState") == "complete")
        wait.until(ec.presence_of_element_located((By.CSS_SELECTOR, ".terminal-topic")))
        _wait_images(driver)
        _prepare_problem_page(driver)

        rect = _problem_rect(driver)
        viewport_height = max(MIN_HEIGHT, min(MAX_HEIGHT, int(rect["height"]) + 20))
        driver.set_window_size(DEFAULT_WIDTH, viewport_height)
        time.sleep(0.2)
        _prepare_problem_page(driver)
        rect = _problem_rect(driver)

        try:
            image = driver.execute_cdp_cmd(
                "Page.captureScreenshot",
                {
                    "format": "png",
                    "captureBeyondViewport": True,
                    "clip": {
                        "x": max(0, float(rect["x"])),
                        "y": max(0, float(rect["y"])),
                        "width": float(rect["width"]),
                        "height": float(min(MAX_HEIGHT, rect["height"])),
                        "scale": 1,
                    },
                },
            )
            output_path.write_bytes(base64.b64decode(image["data"]))
        except Exception:
            if logger:
                logger.warning("CDP 截图失败，回退到元素截图", exc_info=True)
            element = driver.find_element(By.CSS_SELECTOR, ".nk-container")
            element.screenshot(str(output_path))
    finally:
        driver.quit()


def _prepare_problem_page(driver: Any) -> None:
    driver.execute_script(
        """
        const styleId = "codex-nowcoder-screenshot-style";
        let style = document.getElementById(styleId);
        if (!style) {
            style = document.createElement("style");
            style.id = styleId;
            document.head.appendChild(style);
        }
        style.textContent = `
            html, body {
                width: 920px !important;
                min-width: 920px !important;
                overflow: visible !important;
                background: #fff !important;
            }
            .nk-container {
                width: 920px !important;
                min-width: 920px !important;
                max-width: 920px !important;
                overflow: visible !important;
            }
            .content-board {
                width: 920px !important;
                min-width: 920px !important;
                max-width: 920px !important;
                height: auto !important;
                overflow: visible !important;
            }
            .header-bar {
                width: 920px !important;
                min-width: 920px !important;
                max-width: 920px !important;
            }
            .js-left.question-module {
                width: 920px !important;
                min-width: 920px !important;
                max-width: 920px !important;
                height: auto !important;
                overflow: visible !important;
            }
            .terminal-topic {
                width: 900px !important;
                max-width: 900px !important;
                padding-right: 10px !important;
                overflow: visible !important;
            }
            .answer-module,
            #jsCodeEditor,
            #jsVerticalSeparator,
            .topic-popup,
            .fixed-foot,
            .el-dialog__wrapper,
            .v-modal,
            .el-popover,
            .el-popper,
            .mode-tips-popover {
                display: none !important;
                visibility: hidden !important;
                opacity: 0 !important;
                pointer-events: none !important;
            }
        `;
        document.querySelectorAll(".el-dialog__wrapper, .v-modal, .el-popover, .el-popper, .mode-tips-popover")
            .forEach((element) => element.remove());
        document.body.classList.remove("el-popup-parent--hidden");
        document.body.style.overflow = "visible";
        window.scrollTo(0, 0);
        """
    )


def _problem_rect(driver: Any) -> dict[str, float]:
    return driver.execute_script(
        """
        const element = document.querySelector(".nk-container") || document.body;
        const rect = element.getBoundingClientRect();
        const body = document.body;
        const html = document.documentElement;
        const height = Math.max(
            rect.height,
            element.scrollHeight || 0,
            body.scrollHeight || 0,
            html.scrollHeight || 0
        );
        return {
            x: rect.left + window.scrollX,
            y: rect.top + window.scrollY,
            width: Math.min(920, Math.ceil(rect.width || 920)),
            height: Math.max(1200, Math.ceil(height))
        };
        """
    )


def _wait_images(driver: Any) -> None:
    driver.execute_async_script(
        """
        const done = arguments[0];
        const images = Array.from(document.images || []);
        const pending = images.filter((image) => !image.complete);
        if (!pending.length) {
            done();
            return;
        }
        let left = pending.length;
        const finish = () => {
            left -= 1;
            if (left <= 0) {
                done();
            }
        };
        window.setTimeout(done, 3000);
        pending.forEach((image) => {
            image.addEventListener("load", finish, { once: true });
            image.addEventListener("error", finish, { once: true });
        });
        """
    )


def _compress_if_large(path: Path, *, logger: Any | None = None) -> Path:
    if not path.exists() or path.stat().st_size < 5 * 1024 * 1024:
        return path
    try:
        from PIL import Image

        jpg_path = path.with_suffix(".jpg")
        with Image.open(path) as image:
            image.convert("RGB").save(jpg_path, "JPEG", quality=90, optimize=True)
        path.unlink(missing_ok=True)
        return jpg_path
    except Exception:
        if logger:
            logger.warning("题面截图压缩失败，继续使用原图", exc_info=True)
        return path
