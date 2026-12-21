"""Tab5 Mac speech recognition must return text instead of crashing."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))


def _speech_wav(text: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        aiff = Path(tmp) / "in.aiff"
        wav = Path(tmp) / "in.wav"
        subprocess.run(
            ["say", "-v", "Tingting", "-o", str(aiff), text],
            check=True,
            capture_output=True,
            timeout=20,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(aiff), "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", str(wav)],
            check=True,
            capture_output=True,
            timeout=20,
        )
        return wav.read_bytes()


def test_stt_helper_is_an_app_bundle_with_usage_description():
    from tab5_speech import stt_helper_path

    helper = stt_helper_path()
    assert helper is not None
    plist = helper.parents[1] / "Info.plist"
    assert helper.suffix != "" or helper.name
    assert ".app/" in str(helper)
    text = plist.read_text(encoding="utf-8")
    assert "NSSpeechRecognitionUsageDescription" in text
    embedded = helper.read_bytes()
    assert b"NSSpeechRecognitionUsageDescription" in embedded


def test_transcribe_known_chinese_speech():
    from tab5_speech import transcribe_wav

    text = transcribe_wav(_speech_wav("今天天气怎么样"))
    assert text
    assert "天气" in text or "今天" in text
