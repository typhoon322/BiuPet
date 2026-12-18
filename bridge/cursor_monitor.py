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
    "sessionEnd": "COMPLETED",
    # afterAgentResponse / afterAgentThought intentionally omitted: they often
    # arrive after stop and would resurrect WORKING with no real turn.
}

# Tool-ish hooks only count while a user turn is open (after beforeSubmitPrompt,
# before stop/quiet). Prevents stray/late pre·postToolUse from sticking the pet
# on WORKING when no agent turn is active.
_TURN_OPEN_EVENTS = frozenset({"beforeSubmitPrompt"})
_TURN_CLOSE_EVENTS = frozenset({"stop", "sessionEnd", "sessionStart"})
_TURN_GATED_EVENTS = frozenset({
    "preToolUse", "postToolUse", "postToolUseFailure",
})

COMPLETED_HOLD_S = 10.0
StateCallback = Callable[[dict], Coroutine[None, None, None]]


def hook_event_accepted(event: str, turn_active: bool) -> bool:
    """Whether a hook event should update pet state given turn gate."""
    if event not in HOOK_EVENT_TO_STATE:
        return False
    if event in _TURN_GATED_EVENTS and not turn_active:
        return False
    return True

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
        self._quiet_completed = float(mon.get("quiet_completed_sec", 45))
        self._turn_stall = float(mon.get("turn_stall_sec", 180))
        self._cb: StateCallback | None = None
        self._state = "IDLE"
        self._current_task = ""
        self._last_activity = time.monotonic()
        self._completed_at = 0.0
        self._tracked: dict[str, int] = {}
        self._agents: dict[str, dict] = {}
        self._turn_active = False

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
            except Exception as e:
                log.warning("poll error: %s", e)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval)
            except asyncio.TimeoutError:
                pass

    async def _on_hook(self, payload: dict):
        event = str(payload.get("event") or "")
        # Thinking / reply chunks: keep the turn alive without flipping state.
        if event in ("afterAgentThought", "afterAgentResponse") and self._turn_active:
            self._last_activity = time.monotonic()
            log.debug("turn heartbeat (%s)", event)
            return
        was_active = self._turn_active
        if event in _TURN_OPEN_EVENTS:
            self._turn_active = True
        elif event in _TURN_CLOSE_EVENTS:
            self._turn_active = False
        # Late stop after the turn already ended must not re-celebrate.
        if event in ("stop", "sessionEnd") and not was_active \
                and self._state in ("IDLE", "SLEEP", "COMPLETED"):
            log.debug("ignore late %s (state=%s turn_was_active=%s)",
                      event, self._state, was_active)
            return
        if not hook_event_accepted(event, self._turn_active):
            if event in _TURN_GATED_EVENTS:
                log.debug("ignore %s (no active turn)", event)
            return
        state = HOOK_EVENT_TO_STATE[event]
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
            st = path.stat()
            size = st.st_size
        except OSError:
            return
        key = str(path)
        # Skip cold transcripts: still remember size so a later burst is incremental.
        if st.st_mtime < time.time() - 900:
            self._tracked[key] = size
            return
        if key not in self._tracked:
            self._tracked[key] = size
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
            if rec.get("role") == "user":
                self._turn_active = True
            elif not self._turn_active:
                # assistant/tool lines after a closed turn (compaction noise, etc.)
                continue
            # Never yank the global pet out of COMPLETED via a sibling transcript.
            if state == "WORKING" and self._state == "COMPLETED":
                agent = self._agents.setdefault(
                    agent_key, {"state": state, "task": "", "ts": 0.0})
                agent["state"] = state
                agent["task"] = self._current_task
                agent["ts"] = time.time()
                continue
            self._last_activity = time.monotonic()
            task = extract_task_from_transcript_record(rec)
            if task:
                self._current_task = task
            asyncio.get_event_loop().create_task(
                self._apply_state(state, source="jsonl", agent_label=agent_key)
            )

    async def _maybe_quiet_completed(self):
        idle_for = time.monotonic() - self._last_activity
        # Soft complete: show COMPLETED after a pause, but keep the turn open so
        # a long think / slow tool can resume WORKING instead of being ignored.
        if self._state == "WORKING" and idle_for >= self._quiet_completed:
            await self._apply_state("COMPLETED", source="quiet", end_turn=False)
        # Hard-close the gate if Cursor never sends stop (stuck / crashed turn).
        if self._turn_active and idle_for >= self._turn_stall:
            self._turn_active = False
            log.info("turn stalled after %.0fs; closing turn gate", idle_for)

    async def _maybe_hold_completed(self):
        if self._state == "COMPLETED" and self._completed_at:
            if time.monotonic() - self._completed_at >= COMPLETED_HOLD_S:
                await self._apply_state("IDLE", source="timer", end_turn=False)

    async def _apply_state(
        self,
        state: str,
        source: str,
        agent_label: str = "cursor",
        end_turn: bool | None = None,
    ):
        agent = self._agents.setdefault(agent_label, {"state": state, "task": "", "ts": 0.0})
        agent["state"] = state
        agent["task"] = self._current_task
        agent["ts"] = time.time()
        if state == "COMPLETED":
            self._completed_at = time.monotonic()
            # Default: stop/sessionEnd end the turn; quiet/timer do not.
            if end_turn is None:
                end_turn = source.startswith("hook:stop") or source.startswith("hook:sessionEnd")
            if end_turn:
                self._turn_active = False
            # Keep AGENTS list in sync: hook label is often "Cursor" while quiet
            # uses the default "cursor" — flip every still-busy entry.
            for other in self._agents.values():
                if other["state"] in ("WORKING", "WAITING"):
                    other["state"] = "COMPLETED"
                    other["ts"] = time.time()
        elif state == "IDLE":
            for other in self._agents.values():
                if other["state"] in ("WORKING", "WAITING", "COMPLETED"):
                    other["state"] = "IDLE"
                    other["ts"] = time.time()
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