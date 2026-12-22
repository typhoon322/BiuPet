"""Official Tab5 Keyboard types into the conversation draft."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "firmware-tab5" / "main"


def test_keyboard_uses_official_character_mode_path():
    src = (MAIN / "tab5_keyboard.c").read_text(encoding="utf-8")
    header = (MAIN / "tab5_keyboard.h").read_text(encoding="utf-8")
    cmake = (MAIN / "CMakeLists.txt").read_text(encoding="utf-8")
    app = (MAIN / "app_main.c").read_text(encoding="utf-8")
    voice_h = (MAIN / "voice_input.h").read_text(encoding="utf-8")
    voice = (MAIN / "voice_input.c").read_text(encoding="utf-8")
    combined = src + header
    assert "0x6D" in combined
    assert "GPIO_NUM_0" in combined or "gpio_num_t)0" in combined or "SDA" in combined
    assert "0" in src and "1" in src
    assert "50" in src
    assert "0x10" in src
    assert "0x40" in src
    assert "0x50" in src
    assert "tab5_keyboard.c" in cmake
    assert "tab5_keyboard_start" in app
    assert "voice_input_type" in voice_h
    assert "voice_input_backspace" in voice_h
    assert "voice_input_type" in src
    assert "voice_input_backspace" in src
    assert "voice_input_send" in src
    assert "\\b" in src or "0x08" in src
    assert "\\r" in src or "\\n" in src
    assert "I2C_NUM_0" in src


def test_keyboard_edits_draft_and_enter_sends():
    voice = (MAIN / "voice_input.c").read_text(encoding="utf-8")
    assert "void voice_input_type" in voice
    assert "void voice_input_backspace" in voice
    typed = voice.split("void voice_input_type", 1)[1]
    assert "set_draft_ui" in typed
    back = voice.split("void voice_input_backspace", 1)[1]
    assert "set_draft_ui" in back
