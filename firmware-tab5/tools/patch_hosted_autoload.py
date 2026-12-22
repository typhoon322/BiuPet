#!/usr/bin/env python3
"""Stop ESP-Hosted from starting in a global constructor before the scheduler."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOSTED_INIT = (
    ROOT
    / "managed_components"
    / "espressif__esp_hosted"
    / "host"
    / "port"
    / "esp"
    / "freertos"
    / "src"
    / "port_esp_hosted_host_init.c"
)

OLD = """static void __attribute__((constructor)) esp_hosted_host_init(void)
{
	ESP_LOGI(TAG, "ESP Hosted : Host chip_ip[%d]", CONFIG_IDF_FIRMWARE_CHIP_ID);
	ESP_ERROR_CHECK(esp_hosted_init());
}
"""

NEW = """static void __attribute__((constructor)) esp_hosted_host_init(void)
{
	ESP_LOGI(TAG, "ESP Hosted : Host chip_ip[%d], init deferred until UI is up", CONFIG_IDF_FIRMWARE_CHIP_ID);
}
"""


def main() -> int:
    if not HOSTED_INIT.is_file():
        print(f"hosted init source missing: {HOSTED_INIT}")
        return 0
    text = HOSTED_INIT.read_text(encoding="utf-8")
    if NEW in text:
        print("hosted autoload already deferred")
        return 0
    if OLD not in text:
        raise SystemExit("unexpected esp_hosted_host_init constructor")
    HOSTED_INIT.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print(f"patched {HOSTED_INIT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
