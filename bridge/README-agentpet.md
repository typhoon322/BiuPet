# AgentPet (Cursor) — runbook

Mac bridge: **Cursor hooks + agent transcripts** → local HTTP → **BLE** → ESP32 device named `AgentPet`.

## Prerequisites

- Python venv (repo): `/Users/yanx/ESP32/CodexPet/.venv`
- Bluetooth on; optional ESP32 flashed with AgentPet firmware

## Install Cursor hooks

From this worktree:

```bash
/Users/yanx/ESP32/CodexPet/.venv/bin/python bridge/install_cursor_hooks.py
```

- Merges into `~/.cursor/hooks.json` (non-destructive; removes old `cursor_hook.sh` entries first).
- Points at this worktree’s `bridge/cursor_hook.sh` → `http://127.0.0.1:17384/api/hook`.
- **Restart Cursor** (or approve hook commands in the Hooks UI).

## Run the bridge

```bash
cd bridge
/Users/yanx/ESP32/CodexPet/.venv/bin/python main.py          # INFO logs
/Users/yanx/ESP32/CodexPet/.venv/bin/python main.py --debug  # verbose
```

Expect: `bridge starting`, `[hook-server] listening on http://127.0.0.1:17384`, and BLE scan for `AgentPet`. Without a device, BLE connect fails and retries — normal.

Config: `bridge/config.yaml` (`idle_to_sleep_sec`, `quiet_completed_sec`, session roots).

## Flash firmware (AgentPet name)

```bash
cd firmware
pio run -e t-display-s3 -t upload
```

Adjust env in `firmware/platformio.ini` for your board. Device must advertise BLE name **AgentPet** (see `firmware/src/config/config.h`).

## Manual acceptance checklist

| Item | Status |
|------|--------|
| Cursor Agent chat → WORKING | **Pending** — live Agent session + hooks approved in Cursor |
| `stop` / quiet → COMPLETED → IDLE | **Pending** — end-to-end with bridge running |
| Long idle → SLEEP (default 300s) | **Pending** — wait or lower `idle_to_sleep_sec` locally |
| Task line on device | **Pending** — BLE + display; logic covered in unit tests |
| Multi-session `AGENTS` string | **Pending** — two concurrent agent chats |
| Transcripts-only (hooks disabled) | **Partial** — poll + `quiet_completed_sec` in code/tests; manual disable hooks to confirm |
| Usage text or `--` on device | **Pending** — `cursor_usage.read_cursor_usage_text()`; unit test only |
| Device advertises AgentPet | **Pending** — flash firmware + BLE scanner |

**Verified without hardware (automated / smoke):**

- `pytest tests/` — hook event map, transcript/task mapping, usage reader
- Bridge process starts — no `ImportError`; BLE scanner looks for `AgentPet`

## Troubleshooting

- **Only one bridge** should bind port `17384`. Stop other `main.py` instances if hook server fails to start.
- Hook script: `AGENTPET_BRIDGE` overrides the default hook URL.