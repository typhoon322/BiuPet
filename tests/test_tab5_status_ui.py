"""Tab5 UI font is one size up, and the status bar shows device state."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONT_C = ROOT / "firmware-tab5" / "main" / "font_cjk_18.c"
UI_SHELL = ROOT / "firmware-tab5" / "main" / "ui_shell.c"
APP_MAIN = ROOT / "firmware-tab5" / "main" / "app_main.c"
THEME = ROOT / "firmware-tab5" / "main" / "theme.h"


def test_ui_font_is_18px():
    text = FONT_C.read_text(encoding="utf-8")
    assert "Size: 18 px" in text
    assert "font_cjk_18" in text
    theme = THEME.read_text(encoding="utf-8")
    assert "font_cjk_18" in theme
    shell = UI_SHELL.read_text(encoding="utf-8")
    assert "font_cjk_18" in shell
    assert "font_cjk_16" not in shell


def test_status_bar_shows_battery_bluetooth_wifi_and_time():
    shell = UI_SHELL.read_text(encoding="utf-8")
    app = APP_MAIN.read_text(encoding="utf-8")
    for needle in ("battery_label", "bt_label", "wifi_label", "time_label"):
        assert needle in shell
    assert "ui_shell_set_device_status" in shell
    assert "ui_shell_set_device_status" in app
    assert "电池" in shell or "电池" in app
    assert "蓝牙" in shell or "蓝牙" in app
    assert "Wi-Fi" in shell or "Wi-Fi" in app


def test_status_bar_glyphs_are_in_font():
    text = FONT_C.read_text(encoding="utf-8")
    # The generated Opts comment keeps the symbol string.
    m = re.search(r"--symbols\s+(.*?)\s+-o ", text)
    symbols = m.group(1) if m else text
    for label in ("电池", "蓝牙", "Wi-Fi", "已连接", "未连接"):
        for ch in label:
            if ch.isascii():
                continue
            assert ch in symbols, ch
