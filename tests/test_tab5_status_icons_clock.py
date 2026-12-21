"""Status bar uses icons, Bluetooth state is real, and the clock is Asia/Shanghai."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "firmware-tab5" / "main"


def test_status_bar_uses_wifi_bluetooth_battery_icons():
    shell = (MAIN / "ui_shell.c").read_text(encoding="utf-8")
    status = (MAIN / "device_status.c").read_text(encoding="utf-8")
    combined = shell + "\n" + status
    assert "LV_SYMBOL_WIFI" in combined
    assert "LV_SYMBOL_BLUETOOTH" in combined
    assert "LV_SYMBOL_BATTERY" in combined
    assert "Wi-Fi 已连接" not in shell
    assert "Wi-Fi 未连接" not in shell
    assert "蓝牙关" not in shell
    assert "蓝牙开" not in shell
    assert "电池 --" not in shell


def test_bluetooth_status_reports_real_build_state():
    status = (MAIN / "device_status.c").read_text(encoding="utf-8")
    header = (MAIN / "device_status.h").read_text(encoding="utf-8")
    sdk = (ROOT / "firmware-tab5" / "sdkconfig").read_text(encoding="utf-8")
    assert "s_bt_on = false" not in status
    assert "device_status_bt_connected" in status
    assert "device_status_bt_connected" in header
    assert "CONFIG_BT_ENABLED" in status
    assert "# CONFIG_BT_ENABLED is not set" in sdk


def test_clock_uses_asia_shanghai():
    status = (MAIN / "device_status.c").read_text(encoding="utf-8")
    live = (MAIN / "live_session_source.c").read_text(encoding="utf-8")
    combined = status + "\n" + live
    assert "Asia/Shanghai" in combined or "CST-8" in combined
    assert "setenv" in combined and "TZ" in combined
    assert "sntp" in combined.lower() or "esp_netif_sntp" in combined
