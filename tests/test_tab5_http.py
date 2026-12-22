"""Tab5 conversation snapshots are served over LAN HTTP, not USB."""
from __future__ import annotations

import json
import socket
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))


def test_http_service_returns_live_snapshot_json():
    import tab5_http

    snap = {
        "v": 1,
        "status": "已连接",
        "sessions": [
            {
                "id": "abcd1234",
                "title": "CodexPet",
                "status": "working",
                "updated_at": 1,
                "preview": "真实会话",
                "messages": [{"id": "m1", "role": "user", "text": "开始做真实数据吧", "created_at": 1}],
            }
        ],
    }
    server = tab5_http.make_server("127.0.0.1", 0, snapshot_fn=lambda: snap)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        with urllib.request.urlopen(f"http://{host}:{port}/tab5/snapshot", timeout=2) as resp:
            assert resp.status == 200
            assert "application/json" in resp.headers.get("Content-Type", "")
            body = json.loads(resp.read().decode("utf-8"))
        assert body["status"] == "已连接"
        assert body["sessions"][0]["title"] == "CodexPet"
        assert "真实数据" in body["sessions"][0]["messages"][0]["text"]
    finally:
        server.shutdown()
        server.server_close()


def test_udp_discovery_replies_with_http_endpoint():
    import tab5_http

    http_port = 17385
    sock = tab5_http.bind_discovery("127.0.0.1", 0, http_port=http_port, advertise_host="192.168.50.11")
    thread = threading.Thread(
        target=tab5_http.serve_discovery,
        args=(sock,),
        kwargs={"http_port": http_port, "advertise_host": "192.168.50.11"},
        daemon=True,
    )
    thread.start()
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(2)
    try:
        client.sendto(b"TAB5SNAP?", sock.getsockname())
        data, _addr = client.recvfrom(256)
        text = data.decode("utf-8").strip()
        assert text.startswith("TAB5SNAP ")
        assert "192.168.50.11" in text
        assert str(http_port) in text
    finally:
        client.close()
        sock.close()


def test_firmware_live_source_pulls_http_not_usb():
    source = (ROOT / "firmware-tab5" / "main" / "live_session_source.c").read_text(encoding="utf-8")
    assert "esp_http_client" in source or "http://" in source
    assert "usb_serial_jtag_read_bytes" not in source
    assert "TAB5SNAP?" in source
