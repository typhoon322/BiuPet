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
    hook_event_accepted,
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
    assert "afterAgentResponse" not in HOOK_EVENT_TO_STATE


def test_tool_hooks_ignored_outside_active_turn():
    assert hook_event_accepted("beforeSubmitPrompt", turn_active=False) is True
    assert hook_event_accepted("preToolUse", turn_active=False) is False
    assert hook_event_accepted("postToolUse", turn_active=False) is False
    assert hook_event_accepted("preToolUse", turn_active=True) is True
    assert hook_event_accepted("stop", turn_active=True) is True


def test_stop_accepted_even_when_turn_flag_already_cleared():
    # gate function still allows stop; late-stop filtering is in CursorMonitor._on_hook
    assert hook_event_accepted("stop", turn_active=False) is True


def test_quiet_completed_default_is_longer_than_think_gap():
    # Regression: 8s quiet closed turns mid-task; config default must be >= 30s.
    from config import load_config
    cfg = load_config()
    assert float(cfg["monitor"]["quiet_completed_sec"]) >= 30
    assert float(cfg["monitor"]["turn_stall_sec"]) >= 60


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