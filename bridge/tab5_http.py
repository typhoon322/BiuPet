#!/usr/bin/env python3
"""Serve Tab5 conversation snapshots over LAN HTTP and UDP discovery."""
from __future__ import annotations

import argparse
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from tab5_snapshot import build_snapshot

HTTP_PORT = 17385
DISCOVERY_PORT = 17386
SNAPSHOT_PATH = "/tab5/snapshot"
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
) -> ThreadingHTTPServer:
    snapshot_fn = snapshot_fn or build_snapshot

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            print("[tab5-http] " + (fmt % args), flush=True)

        def do_GET(self) -> None:  # noqa: N802
            if self.path.split("?", 1)[0] != SNAPSHOT_PATH:
                self.send_error(404)
                return
            payload = json.dumps(snapshot_fn(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

    return ThreadingHTTPServer((host, port), Handler)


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
    args = parser.parse_args()

    advertise = lan_ip()
    httpd = make_server(args.host, args.port)
    disco = bind_discovery(args.host, args.discovery_port, http_port=args.port, advertise_host=advertise)
    stop = threading.Event()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(
        target=serve_discovery,
        args=(disco, stop),
        kwargs={"http_port": args.port, "advertise_host": advertise},
        daemon=True,
    ).start()
    print(
        f"[tab5-http] serving http://{advertise}:{args.port}{SNAPSHOT_PATH} "
        f"discovery udp/{args.discovery_port}",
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
