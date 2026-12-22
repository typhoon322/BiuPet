#!/usr/bin/env python3
"""Generate gitignored Tab5 Wi-Fi headers from the local CodexPet secrets file."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PLACEHOLDERS = {"your-wifi-ssid", "your-wifi-password", ""}


def _define(text: str, name: str) -> str | None:
    match = re.search(rf'#define\s+{name}\s+"([^"]*)"', text)
    return match.group(1) if match else None


def load_wifi(secrets: Path) -> tuple[str, str]:
    if not secrets.is_file():
        raise SystemExit(f"missing secrets file: {secrets}")
    text = secrets.read_text(encoding="utf-8")
    ssid = _define(text, "WIFI_SSID")
    password = _define(text, "WIFI_PASS")
    if ssid is None or password is None or ssid in PLACEHOLDERS or password in PLACEHOLDERS:
        raise SystemExit("Wi-Fi credentials missing from secrets file")
    return ssid, password


def c_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--secrets", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--mac-host", required=True)
    parser.add_argument("--mac-port", type=int, default=17385)
    parser.add_argument("--discovery-port", type=int, default=17386)
    args = parser.parse_args()

    ssid, password = load_wifi(Path(args.secrets))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "#pragma once\n"
        f'#define TAB5_WIFI_SSID "{c_escape(ssid)}"\n'
        f'#define TAB5_WIFI_PASS "{c_escape(password)}"\n'
        f'#define TAB5_MAC_HOST "{c_escape(args.mac_host)}"\n'
        f"#define TAB5_MAC_PORT {args.mac_port}\n"
        f"#define TAB5_DISCOVERY_PORT {args.discovery_port}\n",
        encoding="utf-8",
    )
    print(f"wrote {out} ssid_len={len(ssid)} pass_len={len(password)} host={args.mac_host}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
