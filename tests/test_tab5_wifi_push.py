"""Mac pushes conversation snapshots to Tab5 over the existing Wi-Fi path."""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))

LIVE = ROOT / "firmware-tab5" / "main" / "live_session_source.c"
HTTP = ROOT / "bridge" / "tab5_http.py"


def test_firmware_accepts_mac_push_and_does_not_only_poll():
    live = LIVE.read_text(encoding="utf-8")
    cmake = (ROOT / "firmware-tab5" / "main" / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "esp_http_server" in live or "httpd" in live
    assert "/tab5/push" in live
    assert "esp_http_server" in cmake
    assert "vTaskDelay(pdMS_TO_TICKS(2000))" not in live


def test_mac_pushes_snapshot_when_conversation_changes():
    import tab5_http

    received: list[dict] = []

    class Tab5(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length)
            received.append(json.loads(body.decode("utf-8")))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

    tab5 = ThreadingHTTPServer(("127.0.0.1", 0), Tab5)
    threading.Thread(target=tab5.serve_forever, daemon=True).start()
    tab5_host, tab5_port = tab5.server_address

    state = {
        "snap": {
            "v": 1,
            "status": "工作中",
            "sessions": [
                {
                    "id": "s1",
                    "title": "demo",
                    "status": "working",
                    "updated_at": 1,
                    "preview": "第一轮",
                    "messages": [{"id": "m1", "role": "user", "text": "第一轮", "created_at": 1}],
                }
            ],
        }
    }

    server = tab5_http.make_server(
        "127.0.0.1",
        0,
        snapshot_fn=lambda: state["snap"],
        push_port=tab5_port,
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stop = threading.Event()
    pusher = threading.Thread(
        target=tab5_http.serve_push,
        args=(server, stop),
        kwargs={"interval": 0.1},
        daemon=True,
    )
    pusher.start()
    try:
        host, port = server.server_address
        with urllib.request.urlopen(f"http://{host}:{port}/tab5/snapshot", timeout=2) as resp:
            assert resp.status == 200
        deadline = time.time() + 2
        while time.time() < deadline and not received:
            time.sleep(0.05)
        assert received, "Mac did not push the current snapshot after Tab5 checked in"
        assert received[-1]["sessions"][0]["messages"][0]["text"] == "第一轮"

        state["snap"] = {
            "v": 1,
            "status": "已连接",
            "sessions": [
                {
                    "id": "s1",
                    "title": "demo",
                    "status": "idle",
                    "updated_at": 2,
                    "preview": "第二轮",
                    "messages": [
                        {"id": "m1", "role": "user", "text": "第一轮", "created_at": 1},
                        {"id": "m2", "role": "agent", "text": "第二轮", "created_at": 2},
                    ],
                }
            ],
        }
        deadline = time.time() + 2
        while time.time() < deadline and (
            not received or received[-1]["sessions"][0]["messages"][-1]["text"] != "第二轮"
        ):
            time.sleep(0.05)
        assert received[-1]["sessions"][0]["messages"][-1]["text"] == "第二轮"
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        tab5.shutdown()
        tab5.server_close()


def test_http_source_starts_push_loop():
    text = HTTP.read_text(encoding="utf-8")
    assert "serve_push" in text
    assert "/tab5/push" in text
