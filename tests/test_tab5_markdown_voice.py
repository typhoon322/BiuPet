"""Tab5 conversation UI renders markdown, sizes short bubbles, and starts voice."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "firmware-tab5" / "main" / "conversation_view.c"
MAIN = ROOT / "firmware-tab5" / "main" / "app_main.c"
HTTP = ROOT / "bridge" / "tab5_http.py"


def test_conversation_renders_markdown_spans():
    text = VIEW.read_text(encoding="utf-8")
    assert "markdown_parse" in text
    assert "lv_spangroup" in text


def test_short_message_bubble_wraps_content():
    text = VIEW.read_text(encoding="utf-8")
    refresh = text.split("void conversation_view_refresh", 1)[1]
    assert "LV_SIZE_CONTENT" in refresh
    assert "lv_obj_set_width(bubble, bubble_w)" not in refresh


def test_voice_input_tts_and_send_are_wired():
    view = VIEW.read_text(encoding="utf-8")
    main = MAIN.read_text(encoding="utf-8")
    http = HTTP.read_text(encoding="utf-8")
    assert "说话" in view
    assert "发送" in view
    assert "voice_input" in main or "voice_input" in view
    assert "/tab5/voice" in http
    assert "/tab5/tts" in http
    assert "/tab5/send" in http


def test_completion_sound_leaves_spoken_announce_hook():
    main = MAIN.read_text(encoding="utf-8")
    audio = (ROOT / "firmware-tab5" / "main" / "audio_cue.c").read_text(encoding="utf-8")
    header = (ROOT / "firmware-tab5" / "main" / "audio_cue.h").read_text(encoding="utf-8")
    assert "audio_play_completion" in main
    assert "audio_announce_completion" in header
    assert "已完成" in audio
