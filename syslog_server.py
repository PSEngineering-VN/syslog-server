"""Cross-platform syslog server with a browser UI.

Stdlib only. Run:  python3 syslog_server.py
Then open:         http://localhost:8080

Listens for UDP syslog on 0.0.0.0:5514 and streams messages to the
browser via Server-Sent Events.
"""

import argparse
import json
import logging
import logging.handlers
import os
import pathlib
import queue
import re
import socketserver
import sys
import threading
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


FACILITIES = [
    "kern", "user", "mail", "daemon", "auth", "syslog", "lpr", "news",
    "uucp", "cron", "authpriv", "ftp", "ntp", "audit", "alert", "clock",
    "local0", "local1", "local2", "local3", "local4", "local5", "local6", "local7",
]
SEVERITIES = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]
PRI_RE = re.compile(r"^<(\d{1,3})>(.*)$", re.DOTALL)

MAX_HISTORY = 2000
history: deque = deque(maxlen=MAX_HISTORY)
history_lock = threading.Lock()
subscribers: list["queue.Queue[dict]"] = []
subscribers_lock = threading.Lock()
message_counter = 0
data_logger: logging.Logger | None = None
data_dir_label: str = "disabled"


def default_data_dir() -> pathlib.Path:
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "syslog-server"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(pathlib.Path.home())
        return pathlib.Path(base) / "syslog-server"
    return pathlib.Path.home() / ".local" / "share" / "syslog-server"


def setup_persistence(data_dir: pathlib.Path, max_mb: int, max_files: int) -> logging.Logger:
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        data_dir / "syslog.log",
        maxBytes=max_mb * 1024 * 1024,
        backupCount=max_files,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger = logging.getLogger("syslog-data")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.handlers.clear()
    logger.addHandler(handler)
    return logger


def parse(raw: bytes, client_addr) -> dict:
    global message_counter
    text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
    facility = severity = ""
    priority = None
    message = text

    m = PRI_RE.match(text)
    if m:
        priority = int(m.group(1))
        message = m.group(2)
        f_idx, s_idx = priority >> 3, priority & 0x07
        if f_idx < len(FACILITIES):
            facility = FACILITIES[f_idx]
        if s_idx < len(SEVERITIES):
            severity = SEVERITIES[s_idx]

    message_counter += 1
    return {
        "id": message_counter,
        "time": datetime.now().isoformat(timespec="milliseconds"),
        "source": f"{client_addr[0]}:{client_addr[1]}",
        "facility": facility,
        "severity": severity,
        "priority": priority,
        "message": message,
        "raw": text,
    }


def broadcast(event: dict):
    with history_lock:
        history.append(event)
    if data_logger is not None:
        try:
            data_logger.info(json.dumps(event, ensure_ascii=False))
        except Exception:
            pass
    with subscribers_lock:
        dead = []
        for q in subscribers:
            try:
                q.put_nowait(event)
            except queue.Full:
                dead.append(q)
        for q in dead:
            subscribers.remove(q)


class UDPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        data, _sock = self.request
        broadcast(parse(data, self.client_address))


class ThreadedUDPServer(socketserver.ThreadingMixIn, socketserver.UDPServer):
    allow_reuse_address = True
    daemon_threads = True


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Syslog Server</title>
<style>
  :root {
    --bg: #0f1419; --panel: #1a2129; --border: #2a323c;
    --text: #e6e6e6; --muted: #8a9199; --accent: #4da3ff;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font: 13px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    height: 100vh; display: flex; flex-direction: column;
  }
  header {
    padding: 10px 14px; background: var(--panel);
    border-bottom: 1px solid var(--border);
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  }
  header h1 { font-size: 14px; margin: 0; color: var(--accent); font-weight: 600; }
  header .status { color: var(--muted); font-size: 12px; }
  header .status.live::before {
    content: ""; display: inline-block; width: 8px; height: 8px;
    background: #4ade80; border-radius: 50%; margin-right: 6px;
    animation: pulse 1.5s ease-in-out infinite;
  }
  @keyframes pulse { 50% { opacity: 0.3; } }
  header .status.paused::before {
    content: ""; display: inline-block; width: 8px; height: 8px;
    background: #f59e0b; border-radius: 50%; margin-right: 6px;
  }
  input, select, button {
    background: #0f1419; color: var(--text); border: 1px solid var(--border);
    padding: 5px 9px; border-radius: 4px; font: inherit;
  }
  button { cursor: pointer; }
  button:hover { border-color: var(--accent); }
  #filter { width: 260px; }
  main { flex: 1; overflow: auto; padding: 0; }
  table { width: 100%; border-collapse: collapse; }
  thead th {
    position: sticky; top: 0; background: var(--panel); z-index: 1;
    text-align: left; padding: 6px 10px; border-bottom: 1px solid var(--border);
    font-weight: 600; font-size: 11px; text-transform: uppercase;
    letter-spacing: 0.5px; color: var(--muted);
  }
  tbody td { padding: 5px 10px; border-bottom: 1px solid #141a20; vertical-align: top; }
  tbody tr:hover { background: #141a20; }
  tbody tr.sel { background: #1f2a36; }
  td.msg { white-space: pre-wrap; word-break: break-word; max-width: 600px; }
  td.time, td.src { color: var(--muted); white-space: nowrap; font-size: 12px; }
  td.sev { font-weight: 600; text-transform: uppercase; font-size: 11px; }
  .sev-emerg, .sev-alert, .sev-crit { color: #ff6b6b; }
  .sev-err { color: #ff9b6b; }
  .sev-warning { color: #ffd86b; }
  .sev-notice { color: #a3e635; }
  .sev-info { color: #6bc1ff; }
  .sev-debug { color: #8a9199; }
  #detail {
    max-height: 180px; overflow: auto; padding: 10px 14px;
    background: var(--panel); border-top: 1px solid var(--border);
    font-size: 12px; white-space: pre-wrap;
  }
  #detail:empty { display: none; }
  footer {
    padding: 6px 14px; background: var(--panel);
    border-top: 1px solid var(--border);
    color: var(--muted); font-size: 11px;
    display: flex; justify-content: space-between;
  }
</style>
</head>
<body>
<header>
  <h1>syslog</h1>
  <span id="status" class="status">connecting…</span>
  <input id="filter" placeholder="filter text…" autofocus>
  <label>severity ≤
    <select id="sev">
      <option value="all">all</option>
      <option>emerg</option><option>alert</option><option>crit</option>
      <option>err</option><option>warning</option><option>notice</option>
      <option>info</option><option>debug</option>
    </select>
  </label>
  <button id="pause">Pause</button>
  <button id="clear">Clear</button>
  <button id="export">Export JSON</button>
</header>
<main>
  <table>
    <thead>
      <tr><th style="width:190px">Time</th><th style="width:150px">Source</th>
          <th style="width:90px">Facility</th><th style="width:90px">Severity</th>
          <th>Message</th></tr>
    </thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<pre id="detail"></pre>
<footer>
  <span id="count">0 messages</span>
  <span>persisting to: <code id="datadir">__DATA_DIR_LABEL__</code></span>
</footer>
<script>
const MAX_ROWS = 2000;
const rowsEl = document.getElementById('rows');
const filterEl = document.getElementById('filter');
const sevEl = document.getElementById('sev');
const pauseBtn = document.getElementById('pause');
const clearBtn = document.getElementById('clear');
const exportBtn = document.getElementById('export');
const statusEl = document.getElementById('status');
const countEl = document.getElementById('count');
const detailEl = document.getElementById('detail');

let messages = [];  // full history
let paused = false;
let selectedId = null;

const SEV_ORDER = ['emerg','alert','crit','err','warning','notice','info','debug'];

function matches(m) {
  const txt = filterEl.value.trim().toLowerCase();
  if (txt && !m.message.toLowerCase().includes(txt) && !m.source.toLowerCase().includes(txt)) return false;
  const sev = sevEl.value;
  if (sev !== 'all' && m.severity) {
    return SEV_ORDER.indexOf(m.severity) <= SEV_ORDER.indexOf(sev);
  }
  return true;
}

function rowHtml(m) {
  const sevClass = m.severity ? `sev-${m.severity}` : '';
  const t = m.time.split('T')[1] || m.time;
  return `<tr data-id="${m.id}" class="${m.id === selectedId ? 'sel' : ''}">
    <td class="time">${t}</td>
    <td class="src">${m.source}</td>
    <td>${m.facility}</td>
    <td class="sev ${sevClass}">${m.severity}</td>
    <td class="msg">${escapeHtml(m.message)}</td>
  </tr>`;
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function render() {
  const filtered = messages.filter(matches);
  const slice = filtered.slice(-MAX_ROWS);
  rowsEl.innerHTML = slice.map(rowHtml).join('');
  countEl.textContent = `${filtered.length} of ${messages.length} messages`;
  if (!paused) window.scrollTo(0, document.body.scrollHeight);
}

function append(m) {
  messages.push(m);
  if (messages.length > MAX_ROWS * 2) messages = messages.slice(-MAX_ROWS);
  if (!paused && matches(m)) {
    rowsEl.insertAdjacentHTML('beforeend', rowHtml(m));
    while (rowsEl.children.length > MAX_ROWS) rowsEl.removeChild(rowsEl.firstChild);
    const main = document.querySelector('main');
    main.scrollTop = main.scrollHeight;
    countEl.textContent = `${messages.filter(matches).length} of ${messages.length} messages`;
  }
}

rowsEl.addEventListener('click', e => {
  const tr = e.target.closest('tr');
  if (!tr) return;
  const id = Number(tr.dataset.id);
  const m = messages.find(x => x.id === id);
  if (!m) return;
  selectedId = id;
  document.querySelectorAll('tr.sel').forEach(r => r.classList.remove('sel'));
  tr.classList.add('sel');
  detailEl.textContent = `[${m.time}] ${m.source}  facility=${m.facility} severity=${m.severity} priority=${m.priority ?? ''}\n${m.raw}`;
});

filterEl.addEventListener('input', render);
sevEl.addEventListener('change', render);

pauseBtn.addEventListener('click', () => {
  paused = !paused;
  pauseBtn.textContent = paused ? 'Resume' : 'Pause';
  statusEl.className = 'status ' + (paused ? 'paused' : 'live');
});

clearBtn.addEventListener('click', () => {
  if (!confirm('Clear all messages?')) return;
  messages = [];
  selectedId = null;
  detailEl.textContent = '';
  render();
});

exportBtn.addEventListener('click', () => {
  const blob = new Blob([JSON.stringify(messages, null, 2)], {type: 'application/json'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `syslog-${new Date().toISOString().replace(/[:.]/g,'-')}.json`;
  a.click();
  URL.revokeObjectURL(url);
});

// Load history, then subscribe to live stream.
fetch('/history').then(r => r.json()).then(rows => {
  messages = rows;
  render();
  const es = new EventSource('/stream');
  es.onopen = () => { statusEl.textContent = 'live'; statusEl.className = 'status live'; };
  es.onerror = () => { statusEl.textContent = 'disconnected'; statusEl.className = 'status'; };
  es.onmessage = e => append(JSON.parse(e.data));
});
</script>
</body>
</html>
"""


class HTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, *_a, **_k):
        pass  # suppress default access log

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            html = INDEX_HTML.replace("__DATA_DIR_LABEL__", data_dir_label)
            self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))
        elif self.path == "/history":
            with history_lock:
                payload = json.dumps(list(history)).encode("utf-8")
            self._send(200, "application/json", payload)
        elif self.path == "/stream":
            self._stream()
        else:
            self._send(404, "text/plain", b"not found")

    def _send(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        q: "queue.Queue[dict]" = queue.Queue(maxsize=1000)
        with subscribers_lock:
            subscribers.append(q)
        try:
            while True:
                try:
                    event = q.get(timeout=15)
                    line = f"data: {json.dumps(event)}\n\n".encode("utf-8")
                    self.wfile.write(line)
                    self.wfile.flush()
                except queue.Empty:
                    # keep-alive comment
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with subscribers_lock:
                if q in subscribers:
                    subscribers.remove(q)


def main():
    global data_logger
    ap = argparse.ArgumentParser(description="Syslog server with web UI")
    ap.add_argument("--syslog-port", type=int, default=5514)
    ap.add_argument("--http-port", type=int, default=8080)
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--data-dir", type=pathlib.Path, default=default_data_dir(),
                    help="directory for persisted logs (default: platform user data dir)")
    ap.add_argument("--max-size-mb", type=int, default=10,
                    help="rotate the log file when it reaches this size (default: 10)")
    ap.add_argument("--max-files", type=int, default=10,
                    help="number of rotated files to keep (default: 10)")
    ap.add_argument("--no-persist", action="store_true",
                    help="disable writing received messages to disk")
    args = ap.parse_args()

    global data_dir_label
    if not args.no_persist:
        data_logger = setup_persistence(args.data_dir, args.max_size_mb, args.max_files)
        data_dir_label = str(args.data_dir)
        print(f"persisting to {args.data_dir / 'syslog.log'} "
              f"(max {args.max_size_mb} MB × {args.max_files} files)")
    else:
        data_dir_label = "disabled"
        print("persistence disabled (--no-persist)")

    udp = ThreadedUDPServer((args.bind, args.syslog_port), UDPHandler)
    threading.Thread(target=udp.serve_forever, daemon=True).start()
    print(f"syslog UDP listening on {args.bind}:{args.syslog_port}")

    http = ThreadingHTTPServer((args.bind, args.http_port), HTTPHandler)
    print(f"web UI at http://localhost:{args.http_port}")
    print("Ctrl+C to stop.")
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")
    finally:
        udp.shutdown()
        http.shutdown()


if __name__ == "__main__":
    main()
