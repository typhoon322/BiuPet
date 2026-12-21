"""Tab5 USB pusher must keep a single serial connection."""
from __future__ import annotations

import sys
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))

import tab5_push  # noqa: E402


class FakeSerial:
    opens = 0

    def __init__(self):
        self.is_open = False
        self.port = None
        self.baudrate = None
        self.timeout = None
        self.write_timeout = None
        self.dsrdtr = None
        self.rtscts = None
        self.dtr = None
        self.rts = None
        self.writes = 0

    def open(self):
        FakeSerial.opens += 1
        self.is_open = True

    def close(self):
        self.is_open = False

    def read(self, _n):
        return b"I tab5_ui: Tab5 conversation UI started\n"

    def write(self, data):
        self.writes += 1
        if self.writes == 1:
            raise serial.SerialTimeoutException("Write timeout")
        return len(data)

    def flush(self):
        return None


def test_write_timeout_does_not_reopen_serial(monkeypatch):
    FakeSerial.opens = 0
    fake = FakeSerial()
    monkeypatch.setattr(tab5_push.serial, "Serial", lambda: fake)
    monkeypatch.setattr(tab5_push, "build_snapshot", lambda: {"v": 1, "status": "已连接", "sessions": []})
    monkeypatch.setattr(tab5_push, "encode_frame", lambda _snap: b"TAB5SNAP:{}\n")

    cycles = {"n": 0}

    def stop_after_few(_seconds):
        cycles["n"] += 1
        if cycles["n"] >= 4:
            raise KeyboardInterrupt

    monkeypatch.setattr(tab5_push.time, "sleep", stop_after_few)
    monkeypatch.setattr(sys, "argv", ["tab5_push.py", "-p", "/dev/cu.fake"])
    try:
        tab5_push.main()
    except KeyboardInterrupt:
        pass
    assert FakeSerial.opens == 1
