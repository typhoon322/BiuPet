#!/usr/bin/env python3
"""Push local Cursor/Codex conversation snapshots to Tab5 over USB serial."""
from __future__ import annotations

import argparse
import glob
import sys
import time

import serial

from tab5_snapshot import build_snapshot, encode_frame


def find_port(explicit: str | None) -> str:
    if explicit:
        return explicit
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    if not ports:
        raise SystemExit("no /dev/cu.usbmodem* Tab5 serial port found")
    return ports[0]


def open_serial(port: str) -> serial.Serial:
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = 115200
    ser.timeout = 0.2
    ser.write_timeout = 8
    ser.dsrdtr = False
    ser.rtscts = False
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def wait_until_ready(ser: serial.Serial, timeout: float = 8.0) -> None:
    ready_deadline = time.time() + timeout
    boot = b""
    while time.time() < ready_deadline:
        boot += ser.read(4096)
        if b"waiting for Mac USB snapshots" in boot or b"Tab5 conversation UI started" in boot:
            break
        time.sleep(0.05)
    for raw in boot.decode("utf-8", "replace").splitlines():
        if any(key in raw for key in ("Speed:", "ST7121", "underrun", "Tab5 conversation UI started", "waiting for Mac USB snapshots")):
            print(f"[tab5-push] boot: {raw}", flush=True)


def write_frame(ser: serial.Serial, frame: bytes) -> None:
    view = memoryview(frame)
    while view:
        n = ser.write(view[:256])
        if not n:
            raise serial.SerialTimeoutException("short write")
        view = view[n:]
    ser.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description="Push live transcripts to Tab5")
    parser.add_argument("-p", "--port", help="serial port, default first cu.usbmodem")
    parser.add_argument("--interval", type=float, default=2.0)
    args = parser.parse_args()

    port = find_port(args.port)
    print(f"[tab5-push] opening {port}", flush=True)
    ser = open_serial(port)
    print(f"[tab5-push] connected {port}", flush=True)
    # Opening USB serial resets Tab5 once; keep this connection open.
    wait_until_ready(ser)
    last = b""
    try:
        while True:
            try:
                snap = build_snapshot()
                frame = encode_frame(snap)
                if frame != last:
                    write_frame(ser, frame)
                    last = frame
                    titles = ", ".join(s["title"] for s in snap["sessions"][:4]) or "(empty)"
                    print(
                        f"[tab5-push] sent {len(snap['sessions'])} sessions "
                        f"status={snap['status']} {titles}",
                        flush=True,
                    )
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                # Do not close/reopen: USB reopen resets the P4.
                print(f"[tab5-push] error: {exc}", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("[tab5-push] stop", flush=True)
        return 0
    finally:
        try:
            ser.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
