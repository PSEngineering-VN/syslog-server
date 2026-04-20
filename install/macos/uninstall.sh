#!/usr/bin/env bash
set -euo pipefail

LABEL="com.syslog-server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ ! -f "$PLIST" ]; then
  echo "Not installed: $PLIST"
  exit 0
fi

launchctl unload "$PLIST" 2>/dev/null || true
rm -f "$PLIST"
echo "Uninstalled: $PLIST"
echo "(Log file $HOME/Library/Logs/syslog-server.log preserved.)"
