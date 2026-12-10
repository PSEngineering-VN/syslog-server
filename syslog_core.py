"""Parsing and workspace storage shared by collector and hub modes."""

import json
import logging
import logging.handlers
import queue
import re
import threading
import uuid
from collections import deque
from datetime import datetime

FACILITIES = [
    "kern", "user", "mail", "daemon", "auth", "syslog", "lpr", "news",
    "uucp", "cron", "authpriv", "ftp", "ntp", "audit", "alert", "clock",
    "local0", "local1", "local2", "local3", "local4", "local5", "local6", "local7",
]
SEVERITIES = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]

PRI_RE = re.compile(r"^<(\d{1,3})>(.*)$", re.DOTALL)
RFC5424_RE = re.compile(
    r"^1\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.*)$", re.DOTALL
)
CEF_RE = re.compile(
    r"^(?:.*?\s)?CEF:(\d+)\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|(.*)$",
    re.DOTALL,
)

MAX_HISTORY = 2000


def parse_5424(message: str):
    m = RFC5424_RE.match(message)
    if not m:
        return None
    timestamp, host, app, procid, msgid, structured_data, msg = m.groups()
    return {
        "format": "5424",
        "fields": {
            "timestamp": timestamp,
            "host": host,
            "app": app,
            "procid": procid,
            "msgid": msgid,
            "structured_data": structured_data,
        },
        "message": msg,
    }


def parse_cef(message: str):
    m = CEF_RE.match(message)
    if not m:
        return None
    version, vendor, product, dev_version, sig_id, name, severity, ext = m.groups()
    return {
        "format": "cef",
        "fields": {
            "cef_version": version,
            "device_vendor": vendor,
            "device_product": product,
            "device_version": dev_version,
            "signature_id": sig_id,
            "name": name,
            "cef_severity": severity,
            "extension": ext,
        },
        "message": name or message,
    }


def parse(raw: bytes, source: str, counter_fn) -> dict:
    text = raw.decode("utf-8", errors="replace").rstrip("\r\n") if isinstance(raw, bytes) else raw.rstrip("\r\n")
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

    fmt = "3164"
    fields = {}
    parsed = parse_cef(message) or parse_5424(message)
    if parsed:
        fmt = parsed["format"]
        fields = parsed["fields"]
        message = parsed["message"]

    return {
        "id": counter_fn(),
        "time": datetime.now().isoformat(timespec="milliseconds"),
        "source": source,
        "facility": facility,
        "severity": severity,
        "priority": priority,
        "format": fmt,
        "fields": fields,
        "message": message,
        "raw": text,
    }


class Workspace:
    """An isolated set of history/subscribers/rules, with optional disk persistence."""

    def __init__(self, ws_id: str, name: str, data_dir=None, max_size_mb=10, max_files=10):
        self.id = ws_id
        self.name = name
        self.created = datetime.now().isoformat(timespec="seconds")
        self.history: deque = deque(maxlen=MAX_HISTORY)
        self.history_lock = threading.Lock()
        self.subscribers: list = []
        self.subscribers_lock = threading.Lock()
        self._counter = 0
        self._counter_lock = threading.Lock()
        self.rules: list = []
        self.rules_lock = threading.Lock()
        self.data_dir = data_dir
        self.data_logger = None
        if data_dir is not None:
            data_dir.mkdir(parents=True, exist_ok=True)
            self.data_logger = self._setup_persistence(data_dir, max_size_mb, max_files)
            self._load_rules()

    def next_id(self) -> int:
        with self._counter_lock:
            self._counter += 1
            return self._counter

    def _setup_persistence(self, data_dir, max_mb, max_files) -> logging.Logger:
        handler = logging.handlers.RotatingFileHandler(
            data_dir / "syslog.log",
            maxBytes=max_mb * 1024 * 1024,
            backupCount=max_files,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger = logging.getLogger(f"syslog-data.{self.id}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.handlers.clear()
        logger.addHandler(handler)
        return logger

    def add_event(self, event: dict):
        with self.history_lock:
            self.history.append(event)
        if self.data_logger is not None:
            try:
                self.data_logger.info(json.dumps(event, ensure_ascii=False))
            except Exception:
                pass
        with self.subscribers_lock:
            dead = []
            for q in self.subscribers:
                try:
                    q.put_nowait(event)
                except queue.Full:
                    dead.append(q)
            for q in dead:
                self.subscribers.remove(q)

    def parse_and_add(self, raw: bytes, source: str) -> dict:
        event = parse(raw, source, self.next_id)
        self.add_event(event)
        return event

    def get_history(self) -> list:
        with self.history_lock:
            return list(self.history)

    def subscribe(self) -> "queue.Queue[dict]":
        q: "queue.Queue[dict]" = queue.Queue(maxsize=1000)
        with self.subscribers_lock:
            self.subscribers.append(q)
        return q

    def unsubscribe(self, q):
        with self.subscribers_lock:
            if q in self.subscribers:
                self.subscribers.remove(q)

    def clear(self):
        with self.history_lock:
            self.history.clear()

    # --- saved rules (highlight/alert presets) ---

    def _rules_path(self):
        return self.data_dir / "rules.json" if self.data_dir else None

    def _load_rules(self):
        path = self._rules_path()
        if path and path.exists():
            try:
                with self.rules_lock:
                    self.rules = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass

    def _save_rules(self):
        path = self._rules_path()
        if path:
            with self.rules_lock:
                path.write_text(json.dumps(self.rules, indent=2), encoding="utf-8")

    def list_rules(self) -> list:
        with self.rules_lock:
            return list(self.rules)

    def add_rule(self, name: str, text: str, severity_max: str, color: str) -> dict:
        rule = {
            "id": uuid.uuid4().hex[:8],
            "name": name,
            "text": text,
            "severity_max": severity_max,
            "color": color,
        }
        with self.rules_lock:
            self.rules.append(rule)
        self._save_rules()
        return rule

    def delete_rule(self, rule_id: str) -> bool:
        with self.rules_lock:
            before = len(self.rules)
            self.rules = [r for r in self.rules if r["id"] != rule_id]
            removed = len(self.rules) != before
        if removed:
            self._save_rules()
        return removed

    # --- reporting ---

    def report(self) -> dict:
        events = self.get_history()
        by_severity: dict = {}
        by_facility: dict = {}
        by_source: dict = {}
        by_format: dict = {}
        for e in events:
            by_severity[e["severity"] or "unknown"] = by_severity.get(e["severity"] or "unknown", 0) + 1
            by_facility[e["facility"] or "unknown"] = by_facility.get(e["facility"] or "unknown", 0) + 1
            by_source[e["source"]] = by_source.get(e["source"], 0) + 1
            by_format[e["format"]] = by_format.get(e["format"], 0) + 1
        return {
            "workspace": self.name,
            "total": len(events),
            "time_range": {
                "first": events[0]["time"] if events else None,
                "last": events[-1]["time"] if events else None,
            },
            "by_severity": by_severity,
            "by_facility": by_facility,
            "by_source": by_source,
            "by_format": by_format,
        }


def import_lines(ws: Workspace, text: str, source: str) -> int:
    """Parse uploaded file content line by line, adding events to the workspace.

    Each line may be our own exported JSON event, or a raw syslog line.
    Returns the number of events imported.
    """
    count = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        event = None
        if line.startswith("{"):
            try:
                candidate = json.loads(line)
                if isinstance(candidate, dict) and "raw" in candidate:
                    candidate["id"] = ws.next_id()
                    candidate.setdefault("source", source)
                    candidate.setdefault("format", "3164")
                    candidate.setdefault("fields", {})
                    event = candidate
            except json.JSONDecodeError:
                event = None
        if event is None:
            event = parse(line, source, ws.next_id)
        ws.add_event(event)
        count += 1
    return count
