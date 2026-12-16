# AgentPet Cursor Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship an independent Cursor-only AgentPet on branch `feature/agentpet-cursor`: Mac bridge monitors Cursor Agent/Chat via hooks + transcripts, BLE drives the existing ESP32 pet renamed AgentPet.

**Architecture:** New `CursorMonitor` owns hook HTTP ingest (reuse `HookServer`) and incremental JSONL polling under `~/.cursor/projects/**/agent-transcripts` and `~/.grok/agent-host-daemon/projects/**/agent-transcripts`. `main.py` becomes Cursor-only (no Codex/DSH/DeepSeek). Firmware only renames strings; BLE UUIDs stay identical. Usage is best-effort local probe → `--` if unavailable.

**Tech Stack:** Python 3.11+ / asyncio, existing bleak + PyYAML bridge, Cursor user hooks (`~/.cursor/hooks.json`), PlatformIO ESP32 firmware (LovyanGFX).

**Spec:** `docs/superpowers/specs/2026-12-16-agentpet-cursor-design.md`

---

## File structure

| File | Responsibility |
|---|---|
| `bridge/cursor_monitor.py` | Hooks + transcript tail → pet states / agents / task |
| `bridge/cursor_usage.py` | Best-effort local Cursor usage string (or `None`) |
| `bridge/cursor_hook.sh` | Forward Cursor hook stdin JSON to bridge HTTP |
| `bridge/install_cursor_hooks.py` | Non-destructively merge AgentPet hooks into `~/.cursor/hooks.json` |
| `bridge/config.yaml` | AgentPet device name + Cursor monitor roots / ports |
| `bridge/config.py` | Expand `session_roots` list paths |
| `bridge/main.py` | Cursor-only StateHub wiring |
| `bridge/ble_server.py` | Docstring / log names only if needed (device name from config) |
| `tests/test_cursor_monitor.py` | Unit tests for mapping / transcript parse / task extract |
| `tests/test_cursor_usage.py` | Usage probe returns None when no signal |
| `firmware/src/config/config.h` | `BLE_DEVICE_NAME "AgentPet"` |
| `firmware/src/main.cpp` | Banner + footer label `DS` → neutral |
| `firmware/src/communication/wifi_server.cpp` | AP SSID / HTML title / DeepSeek label → AgentPet / 用量 |

Out of runtime path (leave files, do not import from `main.py`): `codex_monitor.py`, `dsh_monitor.py`, `install_hooks.py` (Codex), DeepSeek balance helpers.

---

### Task 1: Config for Cursor roots

**Files:**
- Modify: `bridge/config.yaml`
- Modify: `bridge/config.py`

- [ ] **Step 1: Update `bridge/config.yaml`**

Replace device name and monitor section; drop required `dsh` / `deepseek` usage from the happy path (keys may remain commented for reference only):

```yaml
device:
  name: AgentPet
  service_uuid: CDD4DFFB-2FD0-4F2D-9A87-C7D2535B59E0
  state_char_uuid: DA3CDABA-E192-460B-ACF3-B2C59C6A3EE0
  command_char_uuid: 7C9DA1DE-8FE4-4B95-A366-51EA94E3010C
  task_char_uuid: 9578BE09-6CA5-4221-8F83-E26996838F86

connection:
  mode: ble
  scan_timeout: 10
  reconnect_interval: 5

monitor:
  interval: 1
  hook_port: 17384
  # Legacy single-dir key unused by Cursor monitor; kept empty for load_config compat
  session_dir: ~/.cursor/projects
  session_roots:
    - ~/.cursor/projects
    - ~/.grok/agent-host-daemon/projects
  idle_to_sleep_sec: 300
  heartbeat_interval_sec: 2
  offline_timeout_sec: 15
  # After WORKING with no new transcript/hook activity, emit COMPLETED (transcript-only fallback)
  quiet_completed_sec: 8

display:
  send_task: true

debug:
  enabled: false
```

- [ ] **Step 2: Teach `load_config` to expand `session_roots`**

In `bridge/config.py`, after expanding `session_dir`, add:

```python
    roots = cfg.get("monitor", {}).get("session_roots") or []
    if isinstance(roots, list):
        cfg["monitor"]["session_roots"] = [_expand(str(p)) for p in roots]
```

- [ ] **Step 3: Smoke-load config**

Run: `cd bridge && ../.venv/bin/python -c "from config import load_config; c=load_config(); print(c['device']['name'], c['monitor']['session_roots'])"`

Expected: `AgentPet` and two absolute Paths under the user's home.

- [ ] **Step 4: Commit**

```bash
git add bridge/config.yaml bridge/config.py
git commit -m "feat(bridge): AgentPet config with Cursor session_roots"
```

---

### Task 2: Failing tests for transcript / hook mapping

**Files:**
- Create: `tests/test_cursor_monitor.py`
- Modify: `bridge/requirements.txt` (add `pytest` if missing)

- [ ] **Step 1: Add pytest dependency**

Append to `bridge/requirements.txt`:

```text
pytest>=8.0
```

Install: `../.venv/bin/pip install pytest` (from `bridge/` or repo root with the venv).

- [ ] **Step 2: Write failing tests**

Create `tests/test_cursor_monitor.py`:

```python
"""Unit tests for Cursor monitor pure helpers (no BLE)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))

from cursor_monitor import (  # noqa: E402
    HOOK_EVENT_TO_STATE,
    extract_task_from_transcript_record,
    map_transcript_record,
    short_agent_id,
    workspace_label_from_path,
)


def test_hook_event_map_core_events():
    assert HOOK_EVENT_TO_STATE["sessionStart"] == "IDLE"
    assert HOOK_EVENT_TO_STATE["beforeSubmitPrompt"] == "WORKING"
    assert HOOK_EVENT_TO_STATE["preToolUse"] == "WORKING"
    assert HOOK_EVENT_TO_STATE["postToolUse"] == "WORKING"
    assert HOOK_EVENT_TO_STATE["postToolUseFailure"] == "ERROR"
    assert HOOK_EVENT_TO_STATE["stop"] == "COMPLETED"


def test_map_user_transcript_line_working_and_task():
    line = {
        "role": "user",
        "message": {
            "content": [
                {
                    "type": "text",
                    "text": "<user_query>\nfix the sleep bug\n</user_query>",
                }
            ]
        },
    }
    state = map_transcript_record(line)
    assert state == "WORKING"
    task = extract_task_from_transcript_record(line)
    assert "fix the sleep bug" in task


def test_map_assistant_tool_use_working():
    line = {
        "role": "assistant",
        "message": {"content": [{"type": "tool_use", "name": "Shell"}]},
    }
    assert map_transcript_record(line) == "WORKING"


def test_short_agent_id_and_workspace_label():
    p = Path(
        "/Users/x/.cursor/projects/Users-x-ESP32-CodexPet/"
        "agent-transcripts/546b6682-4e05-4098-acb3-f31f69ba8c7b/"
        "546b6682-4e05-4098-acb3-f31f69ba8c7b.jsonl"
    )
    assert short_agent_id(p) == "cursor-546b66"
    assert workspace_label_from_path(p) == "CodexPet"
```

- [ ] **Step 3: Run tests — expect FAIL (module missing)**

Run: `cd /Users/yanx/ESP32/CodexPet && .venv/bin/python -m pytest tests/test_cursor_monitor.py -v`

Expected: `ModuleNotFoundError: cursor_monitor` (or import error).

- [ ] **Step 4: Commit tests + pytest dep**

```bash
git add tests/test_cursor_monitor.py bridge/requirements.txt
git commit -m "test: add failing Cursor monitor mapping tests"
```

---

### Task 3: Implement `cursor_monitor.py`

**Files:**
- Create: `bridge/cursor_monitor.py`

- [ ] **Step 1: Implement module (make tests pass)**

Create `bridge/cursor_monitor.py` with at least:

```python
"""Detect Cursor Agent activity via hooks + agent-transcript JSONL."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Callable, Coroutine

from hook_server import HookServer

log = logging.getLogger("cursor-monitor")

HOOK_EVENT_TO_STATE = {
    "sessionStart": "IDLE",
    "beforeSubmitPrompt": "WORKING",
    "preToolUse": "WORKING",
    "postToolUse": "WORKING",
    "postToolUseFailure": "ERROR",
    "stop": "COMPLETED",
    # Optional / if Cursor emits them:
    "sessionEnd": "COMPLETED",
    "afterAgentResponse": "WORKING",
    "afterAgentThought": "WORKING",
}

COMPLETED_HOLD_S = 10.0
StateCallback = Callable[[dict], Coroutine[None, None, None]]

_USER_QUERY_RE = re.compile(
    r"<user_query>\s*(.*?)\s*</user_query>", re.DOTALL | re.IGNORECASE
)


def short_agent_id(path: Path) -> str:
    stem = path.stem
    return "cursor-" + stem[:6]


def workspace_label_from_path(path: Path) -> str:
    """Best-effort workspace folder name from Cursor/Grok project path."""
    parts = path.parts
    for i, part in enumerate(parts):
        if part == "projects" and i + 1 < len(parts):
            slug = parts[i + 1]
            # Users-yanx-ESP32-CodexPet -> CodexPet
            return slug.split("-")[-1] or slug
    return path.parent.name[:24] or "cursor"


def _first_line(text: str, limit: int = 48) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    m = _USER_QUERY_RE.search(text)
    if m:
        text = m.group(1).strip()
    first = text.splitlines()[0].strip()
    return first[:limit]


def extract_task_from_transcript_record(rec: dict) -> str:
    if rec.get("role") != "user":
        return ""
    msg = rec.get("message") or {}
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
            parts.append(item["text"])
    return _first_line("\n".join(parts))


def map_transcript_record(rec: dict) -> str | None:
    role = rec.get("role")
    if role in ("user", "assistant"):
        return "WORKING"
    return None


class CursorMonitor:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        mon = cfg.get("monitor", {})
        self._roots = [Path(p) for p in (mon.get("session_roots") or [])]
        self._interval = float(mon.get("interval", 1))
        self._hook_port = int(mon.get("hook_port", 17384))
        self._quiet_completed = float(mon.get("quiet_completed_sec", 8))
        self._cb: StateCallback | None = None
        self._state = "IDLE"
        self._current_task = ""
        self._last_activity = time.monotonic()
        self._completed_at = 0.0
        self._tracked: dict[str, int] = {}  # path -> byte offset
        self._agents: dict[str, dict] = {}  # label -> {state, task, ts}

    def set_callback(self, cb: StateCallback):
        self._cb = cb

    async def run(self, stop_event: asyncio.Event):
        hook = HookServer("127.0.0.1", self._hook_port, self._on_hook)
        await asyncio.gather(
            hook.run(stop_event),
            self._poll_loop(stop_event),
            return_exceptions=True,
        )

    async def _poll_loop(self, stop_event: asyncio.Event):
        while not stop_event.is_set():
            try:
                self._poll_transcripts()
                await self._maybe_quiet_completed()
                await self._maybe_hold_completed()
            except Exception as e:  # noqa: BLE001
                log.warning("poll error: %s", e)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval)
            except asyncio.TimeoutError:
                pass

    async def _on_hook(self, payload: dict):
        event = str(payload.get("event") or "")
        state = HOOK_EVENT_TO_STATE.get(event)
        if state is None:
            return
        self._last_activity = time.monotonic()
        task = self._extract_hook_task(payload)
        if task and event not in ("preToolUse", "postToolUse"):
            self._current_task = task
        agent = payload.get("agentId") or "cursor"
        label = str(payload.get("agentName") or agent)
        await self._apply_state(state, source=f"hook:{event}", agent_label=label)

    def _extract_hook_task(self, payload: dict) -> str:
        inner = payload.get("payload")
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                inner = {}
        if not isinstance(inner, dict):
            inner = payload if isinstance(payload, dict) else {}
        for key in ("prompt", "text", "user_message", "command"):
            val = inner.get(key)
            if isinstance(val, str) and val.strip():
                return _first_line(val)
        return ""

    def _poll_transcripts(self):
        for root in self._roots:
            if not root.exists():
                continue
            for path in root.glob("**/agent-transcripts/**/*.jsonl"):
                if "subagents" in path.parts:
                    continue
                self._poll_file(path)

    def _poll_file(self, path: Path):
        try:
            size = path.stat().st_size
        except OSError:
            return
        key = str(path)
        if key not in self._tracked:
            self._tracked[key] = size  # baseline: only new writes
            return
        offset = self._tracked[key]
        if size < offset:
            offset = 0
        if size == offset:
            return
        try:
            with path.open("r", encoding="utf-8") as f:
                f.seek(offset)
                chunk = f.read()
                self._tracked[key] = f.tell()
        except OSError as e:
            log.warning("read %s: %s", path, e)
            return

        label = workspace_label_from_path(path)
        agent_key = f"{label}-{short_agent_id(path)}"
        for line in chunk.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            state = map_transcript_record(rec)
            if not state:
                continue
            self._last_activity = time.monotonic()
            task = extract_task_from_transcript_record(rec)
            if task:
                self._current_task = task
            asyncio.get_event_loop().create_task(
                self._apply_state(state, source="jsonl", agent_label=agent_key)
            )

    async def _maybe_quiet_completed(self):
        if self._state != "WORKING":
            return
        if time.monotonic() - self._last_activity >= self._quiet_completed:
            await self._apply_state("COMPLETED", source="quiet")

    async def _maybe_hold_completed(self):
        if self._state == "COMPLETED" and self._completed_at:
            if time.monotonic() - self._completed_at >= COMPLETED_HOLD_S:
                await self._apply_state("IDLE", source="timer")

    async def _apply_state(self, state: str, source: str, agent_label: str = "cursor"):
        agent = self._agents.setdefault(agent_label, {"state": state, "task": "", "ts": 0.0})
        agent["state"] = state
        agent["task"] = self._current_task
        agent["ts"] = time.time()
        if state == "COMPLETED":
            self._completed_at = time.monotonic()
        if state == self._state:
            return
        self._state = state
        if self._cb:
            await self._cb({
                "state": state,
                "progress": 0,
                "task": self._current_task,
                "timestamp": int(time.time()),
            })
        log.info("state -> %s (%s)", state, source)

    def agents_snapshot(self) -> list[tuple[str, str]]:
        now = time.time()
        active = [(a["ts"], aid, a["state"]) for aid, a in self._agents.items()
                  if now - a.get("ts", 0) <= 120]
        active.sort(reverse=True)
        return [(aid, st) for _, aid, st in active]

    def current_task(self) -> str:
        return self._current_task
```

- [ ] **Step 2: Run unit tests — expect PASS**

Run: `cd /Users/yanx/ESP32/CodexPet && .venv/bin/python -m pytest tests/test_cursor_monitor.py -v`

Expected: all tests PASS.

- [ ] **Step 3: Commit**

```bash
git add bridge/cursor_monitor.py
git commit -m "feat(bridge): add CursorMonitor hooks + transcript tail"
```

---

### Task 4: Cursor hook forwarder + installer

**Files:**
- Create: `bridge/cursor_hook.sh`
- Create: `bridge/install_cursor_hooks.py`

- [ ] **Step 1: Create `bridge/cursor_hook.sh`**

```bash
#!/bin/bash
# Cursor → AgentPet bridge forwarder.
# Cursor passes event name via AGENTPET_HOOK_EVENT env (set in hooks.json command)
# or argv $1; stdin is the hook JSON payload.

set -e
EVENT="${AGENTPET_HOOK_EVENT:-$1}"
BODY=$(cat)
if [ -z "$BODY" ]; then
  BODY='{}'
fi
if [ -z "$EVENT" ]; then
  EVENT="unknown"
fi
BRIDGE_URL="${AGENTPET_BRIDGE:-http://127.0.0.1:17384/api/hook}"

# Cursor hooks expect valid JSON on stdout for some events; always emit allow-ish noop.
curl -s -X POST "$BRIDGE_URL" \
  -H 'Content-Type: application/json' \
  -d "{\"agentId\":\"cursor\",\"agentName\":\"Cursor\",\"event\":\"$EVENT\",\"payload\":$BODY}" \
  --max-time 2 >/dev/null || true

echo '{}'
```

Make executable: `chmod +x bridge/cursor_hook.sh`

- [ ] **Step 2: Create `bridge/install_cursor_hooks.py`**

Non-destructive merge into `~/.cursor/hooks.json` (schema version 1). Events:

`sessionStart`, `beforeSubmitPrompt`, `preToolUse`, `postToolUse`, `postToolUseFailure`, `stop`, `afterAgentResponse`

Each entry: `{"command": "AGENTPET_HOOK_EVENT=<event> \"<absolute cursor_hook.sh>\""}` using absolute path to `bridge/cursor_hook.sh`. Strip previous AgentPet-managed entries (detect by `cursor_hook.sh` in command string) before re-adding.

Print reminder: restart Cursor / check Hooks panel.

- [ ] **Step 3: Dry-run installer logic locally**

Run: `bridge` venv python `install_cursor_hooks.py` once; confirm `~/.cursor/hooks.json` contains AgentPet commands and unrelated hooks (if any) remain.

- [ ] **Step 4: Commit**

```bash
git add bridge/cursor_hook.sh bridge/install_cursor_hooks.py
git commit -m "feat(bridge): Cursor hooks forwarder and installer"
```

---

### Task 5: Cursor-only `main.py` + usage stub

**Files:**
- Create: `bridge/cursor_usage.py`
- Create: `tests/test_cursor_usage.py`
- Modify: `bridge/main.py`

- [ ] **Step 1: Failing usage test**

`tests/test_cursor_usage.py`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
from cursor_usage import read_cursor_usage_text

def test_read_usage_returns_str_or_none():
    val = read_cursor_usage_text()
    assert val is None or isinstance(val, str)
```

- [ ] **Step 2: Implement `cursor_usage.py`**

```python
"""Best-effort Cursor usage/quota text for the pet balance row."""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

log = logging.getLogger("cursor-usage")


def read_cursor_usage_text() -> str | None:
    """Return a short display string, or None if no stable local signal."""
    # Probe 1: ai-tracking DB — currently no token counters observed; keep hook for future.
    db = Path.home() / ".cursor" / "ai-tracking" / "ai-code-tracking.db"
    if db.exists():
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            try:
                # If a future schema adds obvious counters, prefer them here.
                cols = {
                    r[1]
                    for r in con.execute("PRAGMA table_info(conversation_summaries)").fetchall()
                }
                if "tokenCount" in cols or "totalTokens" in cols:
                    row = con.execute(
                        "SELECT COALESCE(SUM(tokenCount),0) FROM conversation_summaries"
                    ).fetchone()
                    if row:
                        return str(int(row[0]))
            finally:
                con.close()
        except Exception as e:  # noqa: BLE001
            log.debug("ai-tracking probe failed: %s", e)

    # Probe 2: optional JSON drop file for manual/experimental feeds
    drop = Path.home() / ".cursor" / "agentpet-usage.json"
    if drop.exists():
        try:
            data = json.loads(drop.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("usage"):
                return str(data["usage"])[:12]
        except Exception as e:  # noqa: BLE001
            log.debug("usage drop file failed: %s", e)
    return None
```

- [ ] **Step 3: Rewrite `main.py` entrypath**

Keep `StateHub` class. Remove CodexMonitor / DshMonitor / DeepSeek `fetch_deepseek_balance` / `UsageTracker` imports and loops.

Wire:

```python
from cursor_monitor import CursorMonitor
from cursor_usage import read_cursor_usage_text
# ...
monitor = CursorMonitor(cfg)
bridge = BleBridge(cfg)
hub = StateHub(bridge.send_state)
monitor.set_callback(hub.report)

async def usage_loop():
    while not stop_event.is_set():
        try:
            text = read_cursor_usage_text()
            await bridge.send_balance(text if text else "--")
            # optional: if text looks numeric, also send_usage
        except Exception as e:
            log.warning("usage loop error: %s", e)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=30)
        except asyncio.TimeoutError:
            pass

async def agents_loop():
    while not stop_event.is_set():
        try:
            agents = monitor.agents_snapshot()
            agents.sort(key=lambda ns: 0 if ns[1] in ("WORKING", "WAITING") else 1)
            seen: dict[str, int] = {}
            parts = []
            for name, st in agents:
                seen[name] = seen.get(name, 0) + 1
                parts.append(f"{name}-{seen[name]}:{AGENT_STATE_NUM.get(st, 0)}")
            await bridge.send_agents(";".join(parts))
            await bridge.send_task(monitor.current_task() or "")
        except Exception as e:
            log.warning("agents loop error: %s", e)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=2)
        except asyncio.TimeoutError:
            pass

# gather: monitor.run, bridge.run, usage_loop, hub.idle_loop, agents_loop
```

Update argparse description to `AgentPet bridge`.

Use `cfg["monitor"].get("idle_to_sleep_sec", 300)` inside `StateHub.idle_loop` instead of hard-coded 300 if easy (optional small cleanup).

- [ ] **Step 4: Run unit tests**

Run: `.venv/bin/python -m pytest tests/test_cursor_monitor.py tests/test_cursor_usage.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge/main.py bridge/cursor_usage.py tests/test_cursor_usage.py
git commit -m "feat(bridge): Cursor-only main loop and usage probe"
```

---

### Task 6: Firmware AgentPet rename (light)

**Files:**
- Modify: `firmware/src/config/config.h`
- Modify: `firmware/src/main.cpp`
- Modify: `firmware/src/communication/wifi_server.cpp`

- [ ] **Step 1: Rename BLE device**

In `firmware/src/config/config.h`:

```cpp
#define BLE_DEVICE_NAME "AgentPet"
```

- [ ] **Step 2: Banners + footer label**

In `firmware/src/main.cpp`:

- `"== CodexPet =="` → `"== AgentPet =="`
- `=== CodexPet phase2: BLE ===` → `=== AgentPet phase2: BLE ===`
- Footer `tft.print("DS ");` → `tft.print("US ");` (usage; keep width similar)

- [ ] **Step 3: Wi‑Fi portal strings**

In `firmware/src/communication/wifi_server.cpp`:

- `AP_SSID = "AgentPet-AP"`
- HTML `<title>AgentPet</title>`
- Heading text AgentPet
- `DeepSeek 余额` → `用量`

- [ ] **Step 4: Build firmware (if PlatformIO available)**

Run from `firmware/`: `pio run` (or the project's usual env).

Expected: build success.

- [ ] **Step 5: Commit**

```bash
git add firmware/src/config/config.h firmware/src/main.cpp firmware/src/communication/wifi_server.cpp
git commit -m "feat(firmware): rename device strings to AgentPet"
```

---

### Task 7: End-to-end verification notes + hook install

**Files:**
- Optional short note in plan completion comment / DevGuide snippet — prefer a tiny `bridge/README-agentpet.md` only if needed; otherwise document in commit message and leave DevGuide alone unless user asks.

- [ ] **Step 1: Install hooks on this machine**

Run: `.venv/bin/python bridge/install_cursor_hooks.py`

- [ ] **Step 2: Start bridge**

Run: `cd bridge && ../.venv/bin/python main.py --debug`

Expected logs: hook server listening; BLE scanning for `AgentPet` (flash firmware first or temporarily keep scanning old name only if device not yet reflashed — **after firmware flash**, name must be AgentPet).

- [ ] **Step 3: Manual acceptance (from spec)**

- [ ] Cursor Agent chat starts → WORKING  
- [ ] stop / quiet → COMPLETED → IDLE  
- [ ] long idle → SLEEP  
- [ ] task line shows user prompt summary  
- [ ] multi-session AGENTS list busy-first  
- [ ] with hooks disabled, transcript growth still → WORKING  
- [ ] usage row `--` or a probed value  
- [ ] device advertises AgentPet  

- [ ] **Step 4: Final commit if any fixups**

```bash
git add -A
git commit -m "fix: AgentPet Cursor port verification follow-ups"
```

(Only if there are follow-up fixes; skip empty commit.)

---

## Spec coverage self-check

| Spec requirement | Task |
|---|---|
| Independent Cursor-only bridge | Task 5 |
| Hooks + transcripts dual channel | Task 3–4 |
| Agent/Chat only (skip subagents path) | Task 3 `_poll_transcripts` skips `subagents` |
| AgentPet naming / firmware light rename | Task 1, 6 |
| BLE UUID unchanged | Task 6 (no UUID edits) |
| Usage best-effort / `--` | Task 5 `cursor_usage.py` |
| New branch `feature/agentpet-cursor` | Already created; all commits stay on it |
| Acceptance checklist | Task 7 |

## Placeholder / consistency notes

- Hook event names use Cursor camelCase (`sessionStart`, `preToolUse`, …), not Codex PascalCase.
- `HookServer` path remains `POST /api/hook` with body `{event, payload, ...}`.
- Transcript COMPLETED without hooks uses `quiet_completed_sec` after WORKING.
- Do not delete Codex/DSH files on this branch; just stop importing them.
