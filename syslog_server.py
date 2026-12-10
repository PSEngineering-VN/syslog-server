"""Cross-platform syslog server with a browser UI.

Stdlib only. Two modes:

  collector (default) — single workspace, optional live UDP syslog listener,
  local disk persistence. This is the portable mode for running at a
  customer site: `python3 syslog_server.py`, open http://localhost:8080.

  hub — multi-workspace web app for the lab server. No UDP listener; each
  workspace is created via the UI and populated by uploading exported log
  files (e.g. ones collected with a collector instance at a customer site).
  Run with `--mode hub`.
"""

import argparse
import json
import os
import pathlib
import queue
import re
import socketserver
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import syslog_core as core
import templates

workspaces: dict = {}
workspaces_lock = threading.Lock()
data_root: pathlib.Path = None
mode = "collector"

DEFAULT_RELEASE_BASE = "https://github.com/PSEngineering-VN/syslog-server/releases/latest/download"
download_links = {
    "macos": f"{DEFAULT_RELEASE_BASE}/syslog-server-macos",
    "windows": f"{DEFAULT_RELEASE_BASE}/syslog-server-windows.exe",
}


def default_data_dir() -> pathlib.Path:
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "syslog-server"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(pathlib.Path.home())
        return pathlib.Path(base) / "syslog-server"
    return pathlib.Path.home() / ".local" / "share" / "syslog-server"


def get_workspace(ws_id: str):
    with workspaces_lock:
        return workspaces.get(ws_id)


def create_workspace(name: str, persist: bool, max_size_mb: int, max_files: int,
                     ws_id: str = None, data_dir: pathlib.Path = None) -> core.Workspace:
    ws_id = ws_id or uuid.uuid4().hex[:8]
    ws_dir = data_dir if data_dir is not None else ((data_root / "workspaces" / ws_id) if persist else None)
    ws = core.Workspace(ws_id, name, data_dir=ws_dir, max_size_mb=max_size_mb, max_files=max_files)
    with workspaces_lock:
        workspaces[ws_id] = ws
    return ws


class UDPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        data, _sock = self.request
        ws = get_workspace("default")
        if ws is not None:
            ws.parse_and_add(data, f"{self.client_address[0]}:{self.client_address[1]}")


class ThreadedUDPServer(socketserver.ThreadingMixIn, socketserver.UDPServer):
    allow_reuse_address = True
    daemon_threads = True


def parse_multipart(content_type: str, body: bytes):
    """Minimal multipart/form-data parser, returns {field_name: (filename, bytes)}."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;]+))', content_type)
    if not m:
        return {}
    boundary = (m.group(1) or m.group(2)).strip().encode()
    parts = body.split(b"--" + boundary)
    fields = {}
    for part in parts:
        part = part.strip(b"\r\n")
        if not part or part == b"--":
            continue
        if b"\r\n\r\n" not in part:
            continue
        header_block, content = part.split(b"\r\n\r\n", 1)
        content = content.rstrip(b"\r\n")
        headers = header_block.decode("utf-8", errors="replace")
        name_m = re.search(r'name="([^"]+)"', headers)
        if not name_m:
            continue
        filename_m = re.search(r'filename="([^"]*)"', headers)
        filename = filename_m.group(1) if filename_m else None
        fields[name_m.group(1)] = (filename, content)
    return fields


class HTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, *_a, **_k):
        pass

    def _send(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, "application/json", json.dumps(obj).encode("utf-8"))

    def _stream(self, ws: core.Workspace):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        q = ws.subscribe()
        try:
            while True:
                try:
                    event = q.get(timeout=15)
                    line = f"data: {json.dumps(event)}\n\n".encode("utf-8")
                    self.wfile.write(line)
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            ws.unsubscribe(q)

    # --- routing ---

    def do_GET(self):
        if mode == "collector":
            self._route_collector_get()
        else:
            self._route_hub_get()

    def do_POST(self):
        if mode == "hub":
            self._route_hub_post()
        else:
            self._send(404, "text/plain", b"not found")

    def do_DELETE(self):
        if mode == "hub":
            self._route_hub_delete()
        else:
            self._send(404, "text/plain", b"not found")

    def _route_collector_get(self):
        ws = get_workspace("default")
        if self.path in ("/", "/index.html"):
            html = templates.render_app_html(
                "Syslog Server", "", data_dir_label,
                show_upload=False, show_rules=False, report_link=None,
            )
            self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))
        elif self.path == "/history":
            self._json(200, ws.get_history())
        elif self.path == "/stream":
            self._stream(ws)
        else:
            self._send(404, "text/plain", b"not found")

    def _route_hub_get(self):
        if self.path == "/":
            with workspaces_lock:
                ws_list = [
                    {"id": w.id, "name": w.name, "created": w.created, "count": len(w.get_history())}
                    for w in workspaces.values()
                ]
            ws_list.sort(key=lambda w: w["created"], reverse=True)
            html = templates.render_hub_home(ws_list, download_links=download_links)
            self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))
            return

        if self.path == "/api/workspaces":
            with workspaces_lock:
                self._json(200, [{"id": w.id, "name": w.name, "created": w.created} for w in workspaces.values()])
            return

        m = re.match(r"^/w/([^/]+)(/.*)?$", self.path)
        if not m:
            self._send(404, "text/plain", b"not found")
            return
        ws_id, sub = m.group(1), m.group(2) or "/"
        ws = get_workspace(ws_id)
        if ws is None:
            self._send(404, "text/plain", b"workspace not found")
            return
        base = f"/w/{ws_id}"

        if sub == "/":
            html = templates.render_app_html(
                f"Syslog Hub — {ws.name}", base, "server-side (hub)",
                show_upload=True, show_rules=True, report_link=f"{base}/report",
                mode="hub", download_links=download_links,
            )
            self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))
        elif sub == "/history":
            self._json(200, ws.get_history())
        elif sub == "/stream":
            self._stream(ws)
        elif sub == "/rules":
            self._json(200, ws.list_rules())
        elif sub == "/report":
            html = templates.render_report_html(ws.report(), base)
            self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))
        elif sub == "/report.json":
            self._json(200, ws.report())
        else:
            self._send(404, "text/plain", b"not found")

    def _route_hub_post(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""

        if self.path == "/api/workspaces":
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "invalid json"})
                return
            name = (payload.get("name") or "").strip() or "unnamed"
            ws = create_workspace(name, persist=True, max_size_mb=10, max_files=10)
            self._json(200, {"id": ws.id, "name": ws.name})
            return

        m = re.match(r"^/w/([^/]+)/upload$", self.path)
        if m:
            ws = get_workspace(m.group(1))
            if ws is None:
                self._json(404, {"error": "workspace not found"})
                return
            content_type = self.headers.get("Content-Type", "")
            fields = parse_multipart(content_type, body)
            file_field = fields.get("file")
            if not file_field:
                self._json(400, {"error": "no file uploaded"})
                return
            filename, content = file_field
            text = content.decode("utf-8", errors="replace")
            imported = core.import_lines(ws, text, source=f"upload:{filename or 'unknown'}")
            self._json(200, {"imported": imported})
            return

        m = re.match(r"^/w/([^/]+)/rules$", self.path)
        if m:
            ws = get_workspace(m.group(1))
            if ws is None:
                self._json(404, {"error": "workspace not found"})
                return
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "invalid json"})
                return
            rule = ws.add_rule(
                name=(payload.get("name") or "").strip() or "rule",
                text=payload.get("text") or "",
                severity_max=payload.get("severity_max") or "all",
                color=payload.get("color") or "#f59e0b",
            )
            self._json(200, rule)
            return

        self._send(404, "text/plain", b"not found")

    def _route_hub_delete(self):
        m = re.match(r"^/w/([^/]+)/rules/([^/]+)$", self.path)
        if m:
            ws = get_workspace(m.group(1))
            if ws is None:
                self._json(404, {"error": "workspace not found"})
                return
            ws.delete_rule(m.group(2))
            self._json(200, {"ok": True})
            return
        self._send(404, "text/plain", b"not found")


data_dir_label = "disabled"


def main():
    global data_dir_label, data_root, mode, download_links

    ap = argparse.ArgumentParser(description="Syslog server with web UI")
    ap.add_argument("--mode", choices=["collector", "hub"], default="collector",
                    help="collector: single workspace + UDP listener (default). "
                         "hub: multi-workspace web app, upload-only, no UDP listener")
    ap.add_argument("--syslog-port", type=int, default=5514, help="collector mode only")
    ap.add_argument("--http-port", type=int, default=8080)
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--data-dir", type=pathlib.Path, default=default_data_dir(),
                    help="directory for persisted logs (default: platform user data dir)")
    ap.add_argument("--max-size-mb", type=int, default=10,
                    help="rotate the log file when it reaches this size (default: 10)")
    ap.add_argument("--max-files", type=int, default=10,
                    help="number of rotated files to keep (default: 10)")
    ap.add_argument("--no-persist", action="store_true",
                    help="disable writing received messages to disk (collector mode only)")
    ap.add_argument("--release-base-url", default=DEFAULT_RELEASE_BASE,
                    help="base URL the hub's collector download buttons link to; "
                         "expects <base>/syslog-server-macos and <base>/syslog-server-windows.exe "
                         f"(default: {DEFAULT_RELEASE_BASE})")
    args = ap.parse_args()

    mode = args.mode
    data_root = args.data_dir
    download_links = {
        "macos": f"{args.release_base_url}/syslog-server-macos",
        "windows": f"{args.release_base_url}/syslog-server-windows.exe",
    }

    if mode == "collector":
        persist = not args.no_persist
        if persist:
            data_dir_label = str(args.data_dir)
            print(f"persisting to {args.data_dir / 'syslog.log'} "
                  f"(max {args.max_size_mb} MB x {args.max_files} files)")
        else:
            data_dir_label = "disabled"
            print("persistence disabled (--no-persist)")
        create_workspace("default", persist=persist, max_size_mb=args.max_size_mb,
                         max_files=args.max_files, ws_id="default",
                         data_dir=args.data_dir if persist else None)

        udp = ThreadedUDPServer((args.bind, args.syslog_port), UDPHandler)
        threading.Thread(target=udp.serve_forever, daemon=True).start()
        print(f"syslog UDP listening on {args.bind}:{args.syslog_port}")
    else:
        args.data_dir.mkdir(parents=True, exist_ok=True)
        print(f"hub mode: workspaces persisted under {args.data_dir / 'workspaces'}")
        print("no UDP listener in hub mode — create a workspace in the UI and upload log files to it")
        udp = None

    http = ThreadingHTTPServer((args.bind, args.http_port), HTTPHandler)
    print(f"web UI at http://localhost:{args.http_port}")
    print("Ctrl+C to stop.")
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")
    finally:
        if udp is not None:
            udp.shutdown()
        http.shutdown()


if __name__ == "__main__":
    main()
