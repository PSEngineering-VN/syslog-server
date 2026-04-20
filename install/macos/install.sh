#!/usr/bin/env bash
# Install syslog-server as a user-level LaunchAgent.
# Usage:
#   ./install.sh [path-to-binary] [--data-dir /path]
# Runs at user login. No sudo required.

set -euo pipefail

BIN=""
DATA_DIR=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --data-dir)
      [[ $# -ge 2 ]] || { echo "--data-dir requires a value" >&2; exit 1; }
      DATA_DIR="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,6p' "$0"; exit 0 ;;
    *)
      if [ -z "$BIN" ]; then BIN="$1"; shift
      else echo "Unexpected argument: $1" >&2; exit 1
      fi ;;
  esac
done

BIN="${BIN:-$(pwd)/syslog-server-macos}"
if [ ! -x "$BIN" ]; then
  echo "Binary not found or not executable: $BIN" >&2
  echo "Usage: $0 [path-to-binary] [--data-dir /path]" >&2
  exit 1
fi
BIN_ABS="$(cd "$(dirname "$BIN")" && pwd)/$(basename "$BIN")"

DEFAULT_DATA="$HOME/Library/Application Support/syslog-server"
if [ -z "$DATA_DIR" ]; then
  read -r -p "Data directory for persisted logs [$DEFAULT_DATA]: " DATA_DIR
  DATA_DIR="${DATA_DIR:-$DEFAULT_DATA}"
fi
mkdir -p "$DATA_DIR"

LABEL="com.syslog-server"
AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST="$AGENTS_DIR/$LABEL.plist"
LOG_DIR="$HOME/Library/Logs"
LOG_FILE="$LOG_DIR/syslog-server.log"

mkdir -p "$AGENTS_DIR" "$LOG_DIR"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$BIN_ABS</string>
    <string>--data-dir</string>
    <string>$DATA_DIR</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$LOG_FILE</string>
  <key>StandardErrorPath</key><string>$LOG_FILE</string>
</dict>
</plist>
EOF

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"

echo "Installed."
echo "  plist:    $PLIST"
echo "  data:     $DATA_DIR"
echo "  run log:  $LOG_FILE"
echo "  UI:       http://localhost:8080"
