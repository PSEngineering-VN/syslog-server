# syslog-server

Cross-platform syslog server with a browser UI. No dependencies beyond Python's stdlib. Two modes, one codebase:

- **collector** (default) — single workspace, live UDP syslog listener, local disk persistence. This is the portable mode: run it directly on a customer's network (Windows or macOS) to capture live syslog traffic, exactly as before.
- **hub** — multi-workspace web app meant to run on the PS Tools lab server. No UDP listener; each workspace is created from the UI and populated by uploading an exported log file (e.g. collected with a collector instance at a customer site), so multiple engineers can each work their own customer's logs without colliding. Adds saved filter/alert rules, RFC 5424 and CEF parsing, and a summary report per workspace.

Collector ways to run it:

- [**Portable**](#portable-no-install) — no install, just run the binary
- [**Install as a background service**](#install-as-a-background-service) — runs at login, auto-restarts
- [**Uninstall**](#uninstall-the-service) — fully remove the service

See [**Hub mode**](#hub-mode-lab-server) below for the lab deployment.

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
--mode          collector (default) or hub
--syslog-port   UDP port to listen on, collector mode only (default: 5514)
--http-port     HTTP/UI port (default: 8080)
--bind          Bind address (default: 0.0.0.0)
--data-dir      directory for persisted logs (default: user data dir — see below)
--max-size-mb   rotate current file at this size (default: 10)
--max-files     number of rotated files to keep (default: 10)
--no-persist    disable writing to disk (collector mode only)
```

## Hub mode (lab server)

```sh
python3 syslog_server.py --mode hub --http-port 8080 --data-dir ./hub-data
```

Open the UI, create a workspace, and either:

- upload a `.log`/`.json` file exported from a collector instance (the **Export JSON** button, or the raw rotating `syslog.log`), or
- upload any plain-text file of raw syslog lines.

Each workspace keeps its own history, saved rules, and report, persisted under `<data-dir>/workspaces/<id>/`. There is no UDP listener in hub mode — it's for consolidated analysis of logs collected elsewhere, not live capture.

**Saved rules** (per workspace) are named filter presets: a text match plus a max severity, with a highlight color. Use them to flag recurring patterns (e.g. auth failures) across an upload; "apply" sets the live filter, flagged rows get a colored highlight whether or not the filter is active.

**Reports** (`/w/<id>/report`) summarize a workspace's messages by severity, facility, source, and format, with a JSON export for pasting into a customer deliverable.

### Deploying on the PS Tools lab server

This repo is built as a Docker image (see `Dockerfile`) and wired into the shared `ps-tools-frontend` compose stack as the `syslog-hub` service, published on port `8083` (proxied by the existing nginx LXC, same pattern as the other lab apps — see that repo's `HANDOVER.md`/`SETUP.md`):

```sh
cd /opt/ps-tools-frontend
docker compose up -d syslog-hub
```

Data persists in the `syslog-hub-data` named volume.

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
