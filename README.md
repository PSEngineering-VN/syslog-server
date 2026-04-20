# syslog-server

Cross-platform syslog server with a browser UI. UDP listener + live log stream via Server-Sent Events. No dependencies beyond Python's stdlib.

Three ways to run it:

- [**Portable**](#portable-no-install) — no install, just run the binary
- [**Install as a background service**](#install-as-a-background-service) — runs at login, auto-restarts
- [**Uninstall**](#uninstall-the-service) — fully remove the service

## Portable (no install)

Download the binary for your OS from the [Releases](../../releases) page and run it. Nothing is written to your system outside the program's working directory.

```sh
# macOS
chmod +x syslog-server-macos
./syslog-server-macos
```

```cmd
:: Windows
syslog-server-windows.exe
```

From source (requires Python 3.9+):

```sh
python3 syslog_server.py
```

Then open <http://localhost:8080>. Stops when you close the terminal / press Ctrl+C.

## Install as a background service

**User-level only.** No admin/sudo required. Survives reboots, restarts on crash. Stops if the user logs out.

**What gets installed:**

| OS      | File                                               |
| ------- | -------------------------------------------------- |
| macOS   | `~/Library/LaunchAgents/com.syslog-server.plist`   |
| macOS   | `~/Library/Logs/syslog-server.log`                 |
| Windows | Scheduled Task `syslog-server` (user scope)        |
| Windows | `%LOCALAPPDATA%\syslog-server\syslog-server.log`   |

No registry edits, no system paths, no root. Fully reversible via the uninstall script below.

You'll be prompted for a data directory (where the rotating `syslog.log` is written). Press Enter to accept the platform default, or type a path. Pass `--data-dir` / `-DataDir` to skip the prompt.

**macOS:**

```sh
# Interactive (prompts for data dir)
./install/macos/install.sh /path/to/syslog-server-macos

# Non-interactive
./install/macos/install.sh /path/to/syslog-server-macos --data-dir /Volumes/logs/syslog
```

If the binary is in the current directory you can omit the path argument. The script loads the agent immediately — it'll also start automatically at every login.

Tail the operational log to confirm it's running:

```sh
tail -f ~/Library/Logs/syslog-server.log
```

**Windows** (run in PowerShell):

```powershell
# Interactive
.\install\windows\install.ps1 -BinaryPath C:\path\to\syslog-server-windows.exe

# Non-interactive
.\install\windows\install.ps1 -BinaryPath C:\syslog-server-windows.exe -DataDir D:\logs\syslog
```

Tail the operational log:

```powershell
Get-Content $env:LOCALAPPDATA\syslog-server\syslog-server-run.log -Wait
```

Either way, open <http://localhost:8080> to see the UI.

## Uninstall the service

**macOS:**

```sh
./install/macos/uninstall.sh
```

Unloads the agent and deletes the plist. Logs are **preserved** so you don't lose data by accident. Remove them manually if desired:

```sh
rm ~/Library/Logs/syslog-server.log                            # operational log
rm -rf ~/Library/Application\ Support/syslog-server            # persisted syslog data
```

**Windows** (PowerShell):

```powershell
.\install\windows\uninstall.ps1
```

Stops and unregisters the Scheduled Task. Logs preserved. Remove manually:

```powershell
Remove-Item -Recurse $env:LOCALAPPDATA\syslog-server
```

**Verify it's gone:**

```sh
# macOS — should print nothing
launchctl list | grep syslog-server
```

```powershell
# Windows — should say "No MSFT_ScheduledTask objects found"
Get-ScheduledTask -TaskName syslog-server
```

## Options

```
--syslog-port   UDP port to listen on (default: 5514)
--http-port     HTTP/UI port (default: 8080)
--bind          Bind address (default: 0.0.0.0)
--data-dir      directory for persisted logs (default: user data dir — see below)
--max-size-mb   rotate current file at this size (default: 10)
--max-files     number of rotated files to keep (default: 10)
--no-persist    disable writing to disk
```

Port 514 (the standard syslog port) requires admin/root. Stick with 5514 unless you need the standard port and are running elevated.

## Log persistence

Every message is also written to disk as a JSON line in `syslog.log` inside the data directory. When the file hits `--max-size-mb`, it rotates:

```
syslog.log      ← currently being written
syslog.log.1    ← previous file
syslog.log.2    ← older still
…
syslog.log.N    ← oldest kept; dropped on next rotation
```

Total disk footprint ≈ `max-size-mb × (max-files + 1)` MB. Defaults give ~110 MB.

**Default data directory:**

| OS      | Path                                                        |
| ------- | ----------------------------------------------------------- |
| macOS   | `~/Library/Application Support/syslog-server/`              |
| Windows | `%LOCALAPPDATA%\syslog-server\`                             |
| Linux   | `~/.local/share/syslog-server/`                             |

Each line is a JSON object. To tail and pretty-print:

```sh
tail -f ~/Library/Application\ Support/syslog-server/syslog.log | python3 -m json.tool
```

To grep for a string:

```sh
grep 'disk' ~/Library/Application\ Support/syslog-server/syslog.log*
```

Disable persistence with `--no-persist` if you only want the live UI.

## Send a test message

macOS / Linux:

```sh
echo "<134>test: hello world" | nc -u -w1 127.0.0.1 5514
```

Windows PowerShell:

```powershell
$u = New-Object System.Net.Sockets.UdpClient
$b = [Text.Encoding]::UTF8.GetBytes("<134>test: hello world")
$u.Send($b, $b.Length, "127.0.0.1", 5514) | Out-Null
```

The `<134>` is the RFC 3164 priority header (facility=local0, severity=info). Messages without a header show up as raw text.

## Point devices at it

Most network gear (routers, switches, firewalls) accepts a syslog server IP and port in its logging settings. Point them at your machine's LAN IP on port 5514.

## Build locally

```sh
pip install pyinstaller
pyinstaller --onefile --name syslog-server syslog_server.py
# → dist/syslog-server (or dist/syslog-server.exe on Windows)
```

CI builds both platforms on every push via `.github/workflows/build.yml`. Tagging `v*` (e.g. `v0.1.0`) publishes a GitHub Release with both binaries attached.

## Notes

- Released binaries are **unsigned**. macOS will show a Gatekeeper warning on first launch (right-click → Open); Windows will show SmartScreen.
- In-memory history is capped at 2000 messages. Use **Export JSON** in the UI to save before it rolls over. (Persistent on-disk logging is on the roadmap.)
