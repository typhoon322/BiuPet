"""Tab5 must not flash the conversation UI on every snapshot poll."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "firmware-tab5" / "main" / "conversation_view.c"
APPLY_H = ROOT / "firmware-tab5" / "main" / "live_session_apply.h"
APPLY_C = ROOT / "firmware-tab5" / "main" / "live_session_apply.c"
LIVE = ROOT / "firmware-tab5" / "main" / "live_session_source.c"


def test_conversation_refresh_does_not_fade_every_poll():
    text = VIEW.read_text(encoding="utf-8")
    refresh = text.split("void conversation_view_refresh", 1)[1]
    assert "fade_in(" not in refresh


def test_identical_snapshot_does_not_force_ui_refresh():
    header = APPLY_H.read_text(encoding="utf-8")
    apply_c = APPLY_C.read_text(encoding="utf-8")
    live = LIVE.read_text(encoding="utf-8")
    assert "live_session_json_unchanged" in header
    assert "live_session_json_unchanged" in apply_c
    assert "live_session_json_unchanged" in live
    assert "updated_at" not in apply_c.split("bool live_session_json_unchanged", 1)[1].split("bool live_session_apply_json", 1)[0]
