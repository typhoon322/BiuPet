"""Tab5 must start the UI before ESP-Hosted, and must not auto-init hosted in a constructor."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "firmware-tab5" / "tools" / "patch_hosted_autoload.py"
CMAKE = ROOT / "firmware-tab5" / "main" / "CMakeLists.txt"
APP_MAIN = ROOT / "firmware-tab5" / "main" / "app_main.c"
LIVE = ROOT / "firmware-tab5" / "main" / "live_session_source.c"
HOSTED_INIT = (
    ROOT
    / "firmware-tab5"
    / "managed_components"
    / "espressif__esp_hosted"
    / "host"
    / "port"
    / "esp"
    / "freertos"
    / "src"
    / "port_esp_hosted_host_init.c"
)


def test_hosted_autoload_patch_is_wired_into_build():
    cmake = CMAKE.read_text(encoding="utf-8")
    assert PATCH.is_file()
    assert "patch_hosted_autoload.py" in cmake


def test_hosted_constructor_does_not_init_before_scheduler():
    assert HOSTED_INIT.is_file()
    text = HOSTED_INIT.read_text(encoding="utf-8")
    ctor = text.split("esp_hosted_host_init(void)", 1)[1].split("esp_hosted_host_deinit", 1)[0]
    assert "esp_hosted_init" not in ctor


def test_wifi_start_initializes_hosted_after_ui():
    live = LIVE.read_text(encoding="utf-8")
    app = APP_MAIN.read_text(encoding="utf-8")
    assert "esp_hosted_init" in live
    brightness_at = app.find("bsp_display_brightness_set")
    live_at = app.find("live_session_source_start")
    assert brightness_at != -1 and live_at != -1
    assert brightness_at < live_at
