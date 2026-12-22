#!/usr/bin/env python3
"""Serve Tab5 conversation snapshots over LAN HTTP and UDP discovery."""
from __future__ import annotations

import argparse
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlparse

from tab5_snapshot import build_snapshot
from tab5_speech import append_inbox, synthesize_wav, transcribe_wav

HTTP_PORT = 17385
DISCOVERY_PORT = 17386
PUSH_PORT = 17387
SNAPSHOT_PATH = "/tab5/snapshot"
VOICE_PATH = "/tab5/voice"
TTS_PATH = "/tab5/tts"
SEND_PATH = "/tab5/send"
PUSH_PATH = "/tab5/push"
DISCOVERY_QUERY = b"TAB5SNAP?"


def lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.168.50.1", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def make_server(
    host: str,
    port: int,
    snapshot_fn: Callable[[], dict] | None = None,
    transcribe_fn: Callable[[bytes], str] | None = None,
    tts_fn: Callable[[str], bytes] | None = None,
    send_fn: Callable[[str, str], dict] | None = None,
    push_port: int = PUSH_PORT,
) -> ThreadingHTTPServer:
    snapshot_fn = snapshot_fn or build_snapshot
    transcribe_fn = transcribe_fn or transcribe_wav
    tts_fn = tts_fn or synthesize_wav
    send_fn = send_fn or (lambda text, session_id: append_inbox(text, session_id))
    cache_lock = threading.Lock()
    cache: dict = {"at": 0.0, "payload": b""}

    def cached_snapshot() -> bytes:
        now = time.time()
        with cache_lock:
            if cache["payload"] and now - cache["at"] < 0.4:
                return cache["payload"]
        payload = json.dumps(snapshot_fn(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        with cache_lock:
            cache["at"] = time.time()
            cache["payload"] = payload
        return payload

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            print("[tab5-http] " + (fmt % args), flush=True)

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return b""
            return self.rfile.read(length)

        def _send(self, status: int, content_type: str, payload: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == SNAPSHOT_PATH:
                client_ip = self.client_address[0]
                with self.server.client_lock:  # type: ignore[attr-defined]
                    self.server.clients[client_ip] = time.time()  # type: ignore[attr-defined]
                self._send(200, "application/json; charset=utf-8", cached_snapshot())
                return
            if parsed.path == TTS_PATH:
                text = parse_qs(parsed.query).get("text", [""])[0]
                try:
                    wav = tts_fn(text)
                except Exception:
                    wav = b""
                if not wav:
                    self.send_error(500)
                    return
                self._send(200, "audio/wav", wav)
                return
            self.send_error(404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            body = self._read_body()
            if parsed.path == VOICE_PATH:
                try:
                    text = transcribe_fn(body)
                except Exception:
                    text = ""
                print(
                    "[tab5-http] voice bytes=%d text_len=%d" % (len(body), len(text or "")),
                    flush=True,
                )
                payload = json.dumps({"text": text}, ensure_ascii=False).encode("utf-8")
                self._send(200, "application/json; charset=utf-8", payload)
                return
            if parsed.path == SEND_PATH:
                text = ""
                session_id = ""
                try:
                    data = json.loads(body.decode("utf-8") or "{}")
                    text = str(data.get("text") or "")
                    session_id = str(data.get("session_id") or "")
                except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                    text = body.decode("utf-8", errors="ignore")
                item = send_fn(text, session_id)
                payload = json.dumps({"ok": True, "id": item.get("id", "")}, ensure_ascii=False).encode("utf-8")
                self._send(200, "application/json; charset=utf-8", payload)
                return
            self.send_error(404)

    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.snapshot_fn = snapshot_fn  # type: ignore[attr-defined]
    httpd.push_port = push_port  # type: ignore[attr-defined]
    httpd.clients = {}  # type: ignore[attr-defined]
    httpd.client_lock = threading.Lock()  # type: ignore[attr-defined]
    return httpd


def _push_payload(host: str, port: int, payload: bytes) -> bool:
    req = urllib.request.Request(
        f"http://{host}:{port}{PUSH_PATH}",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def serve_push(
    server: ThreadingHTTPServer,
    stop: threading.Event | None = None,
    interval: float = 0.4,
) -> None:
    last = b""
    snapshot_fn = getattr(server, "snapshot_fn", build_snapshot)
    push_port = int(getattr(server, "push_port", PUSH_PORT))
    while stop is None or not stop.is_set():
        try:
            payload = json.dumps(snapshot_fn(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except Exception:
            payload = b""
        if payload and payload != last:
            with server.client_lock:  # type: ignore[attr-defined]
                clients = list(server.clients)  # type: ignore[attr-defined]
            pushed = False
            for host in clients:
                if _push_payload(host, push_port, payload):
                    pushed = True
            if pushed or not clients:
                last = payload if pushed else last
                if pushed:
                    print("[tab5-http] pushed snapshot bytes=%d clients=%d" % (len(payload), len(clients)), flush=True)
        if stop is None:
            time.sleep(interval)
        else:
            stop.wait(interval)


def bind_discovery(
    host: str,
    port: int,
    http_port: int,
    advertise_host: str,
) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.settimeout(0.5)
    return sock


def serve_discovery(
    sock: socket.socket,
    stop: threading.Event | None = None,
    http_port: int = HTTP_PORT,
    advertise_host: str | None = None,
) -> None:
    advertise_host = advertise_host or lan_ip()
    while stop is None or not stop.is_set():
        try:
            data, addr = sock.recvfrom(256)
        except socket.timeout:
            continue
        except OSError:
            break
        if data.strip() != DISCOVERY_QUERY:
            continue
        reply = f"TAB5SNAP {advertise_host} {http_port}\n".encode("utf-8")
        try:
            sock.sendto(reply, addr)
        except OSError:
            continue


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve Tab5 snapshots on the LAN")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=HTTP_PORT)
    parser.add_argument("--discovery-port", type=int, default=DISCOVERY_PORT)
    parser.add_argument("--push-port", type=int, default=PUSH_PORT)
    args = parser.parse_args()

    advertise = lan_ip()
    httpd = make_server(args.host, args.port, push_port=args.push_port)
    disco = bind_discovery(args.host, args.discovery_port, http_port=args.port, advertise_host=advertise)
    stop = threading.Event()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(
        target=serve_discovery,
        args=(disco, stop),
        kwargs={"http_port": args.port, "advertise_host": advertise},
        daemon=True,
    ).start()
    threading.Thread(target=serve_push, args=(httpd, stop), daemon=True).start()
    print(
        f"[tab5-http] serving http://{advertise}:{args.port}{SNAPSHOT_PATH} "
        f"push tcp/{args.push_port}{PUSH_PATH} discovery udp/{args.discovery_port}",
        flush=True,
    )
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("[tab5-http] stop", flush=True)
    finally:
        stop.set()
        httpd.shutdown()
        httpd.server_close()
        disco.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
