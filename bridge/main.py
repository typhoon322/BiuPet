#!/usr/bin/env python3
"""AgentPet Mac bridge: Cursor agent state -> BLE -> ESP32 pet."""
import argparse
import asyncio
import logging
import signal
import time

from config import load_config
from cursor_monitor import CursorMonitor
from cursor_usage import read_cursor_usage_text
from ble_server import BleBridge
from protocol import STATE_ENUM as AGENT_STATE_NUM

log = logging.getLogger("agentpet-bridge")


class StateHub:
    """Merge multiple agent monitors; most-recent-activity wins, idle->SLEEP here."""

    COMPLETED_HOLD_S = 10.0  # keep the celebration visible for at least this long

    def __init__(self, send_fn, on_completed=None):
        self._send = send_fn
        self._on_completed = on_completed   # called when a session finishes
        self._state = "IDLE"
        self._last_activity = time.monotonic()
        self._completed_at = 0.0
        self._pending_state = None

    async def report(self, state: dict):
        self._last_activity = time.monotonic()
        s = state.get("state", "IDLE")
        if s == "COMPLETED":
            self._completed_at = time.monotonic()
            if self._state != "COMPLETED":
                self._state = "COMPLETED"
                await self._send(state)
                if self._on_completed:
                    self._on_completed()
            return
        # during the COMPLETED celebration, buffer the incoming state so the
        # animation has time to show. WORKING is buffered too: soft-quiet may
        # complete mid-think, then a tool resumes the turn after the hold.
        # (Hard stop clears the turn gate so stray tools never reach here.)
        if self._state == "COMPLETED" and time.monotonic() - self._completed_at < self.COMPLETED_HOLD_S:
            self._pending_state = state
            return
        if s != self._state:
            self._state = s
            await self._send(state)

    async def idle_loop(self, stop_event, idle_to_sleep_sec: float = 300):
        while not stop_event.is_set():
            await asyncio.sleep(0.2)
            if self._state == "COMPLETED" \
                    and time.monotonic() - self._completed_at >= self.COMPLETED_HOLD_S:
                if self._pending_state is not None:
                    p = self._pending_state
                    self._pending_state = None
                    self._state = p.get("state", "IDLE")
                    await self._send(p)
                else:
                    # Hold ended with no follow-up (WORKING was intentionally
                    # dropped during celebration) — fall back to IDLE.
                    self._state = "IDLE"
                    await self._send({
                        "state": "IDLE", "progress": 0, "task": "",
                        "timestamp": int(time.time()),
                    })
            elif self._state == "IDLE" and time.monotonic() - self._last_activity >= idle_to_sleep_sec:
                await self.report({
                    "state": "SLEEP", "progress": 0, "task": "", "timestamp": int(time.time()),
                })


async def main():
    parser = argparse.ArgumentParser(description="AgentPet bridge")
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="[%(name)s] %(levelname)s: %(message)s",
    )

    cfg = load_config()
    monitor = CursorMonitor(cfg)
    bridge = BleBridge(cfg)
    hub = StateHub(bridge.send_state)
    monitor.set_callback(hub.report)

    stop_event = asyncio.Event()
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    idle_to_sleep_sec = cfg.get("monitor", {}).get("idle_to_sleep_sec", 300)

    async def usage_loop():
        while not stop_event.is_set():
            try:
                text = read_cursor_usage_text()
                await bridge.send_balance(text if text else "--")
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

    log.info("bridge starting")
    await asyncio.gather(
        monitor.run(stop_event),
        bridge.run(stop_event),
        usage_loop(),
        hub.idle_loop(stop_event, idle_to_sleep_sec),
        agents_loop(),
        return_exceptions=True,
    )


if __name__ == "__main__":
    asyncio.run(main())