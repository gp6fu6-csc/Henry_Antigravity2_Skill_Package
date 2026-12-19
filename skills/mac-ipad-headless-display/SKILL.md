---
name: mac-ipad-headless-display
description: Deploy and troubleshoot headless Mac (Mac mini / Mac Studio) + iPad (iPad Pro / iPad mini) display setups using BetterDisplay Virtual Screen, macOS Sidecar, and Apple Shortcuts. Use this skill whenever the user wants to use an iPad as the sole or primary display for a headless Mac, fix Sidecar failing after Mac sleep, prevent BetterDisplay virtual screens from conflicting/freezing with physical HDMI displays, switch Sidecar between multiple iPads, or generate/update iPad Shortcuts for remote Sidecar connection.
---

# Mac + iPad Headless Display Setup (BetterDisplay + Sidecar)

Deploy a resilient, zero-conflict headless Mac display workflow where iPad Pro / iPad mini acts as the primary screen via Apple Sidecar + BetterDisplay, without sleep drops, IP drift, multi-iPad lockouts, or HDMI WindowServer deadlocks.

## Why Naive Setups Fail (Key Design Rules)

1. **Single-Sidecar Mutual Exclusion**: macOS native Sidecar allows **only 1 active iPad** at a time. Connecting iPad B while iPad A is still marked `on` fails (`Failed.`). Every switch shortcut must **disconnect other iPads first, wait 1s, then connect the target iPad**.
2. **DHCP IP Drift & Name/Space Bugs**: Never hardcode `192.168.x.x` or raw device names (device names can contain leading spaces or non-ASCII characters). Always use **`<LocalHostName>.local:55777`** (mDNS) and **hardware UUIDs** from BetterDisplay `sidecarList`.
3. **Background HTTP vs Safari Tabs**: Use Apple Shortcuts `Get Contents of URL` (`is.workflow.actions.downloadurl`), not `Open URL`, so triggering Sidecar does not spawn Safari tabs.
4. **HDMI vs Virtual Screen Deadlock**: Never mirror a 16:9 Virtual Screen with a 4:3 Sidecar display and a physical HDMI monitor simultaneously. Use BetterDisplay's **Association (Disconnect when physical display is online)** so the Virtual Screen automatically steps down whenever HDMI is plugged in.

---

## Step 1: Audit Current Mac & BetterDisplay State

Gather facts before changing anything. Run:

```bash
sw_vers && uname -m
scutil --get LocalHostName
pmset -g
defaults read /Library/Preferences/com.apple.loginwindow.plist autoLoginUser 2>&1 || true
system_profiler SPDisplaysDataType
lsof -i :55777 || true
curl -s "http://127.0.0.1:55777/get?sidecarList"
curl -s "http://127.0.0.1:55777/get?proAvailable"
```

**Completion criterion**: You have verified `LocalHostName`, BetterDisplay HTTP port `55777` is listening, `sidecarList` returns the target iPad UUIDs, and you know the current `pmset` and display states.

---

## Step 2: Configure Anti-Sleep & Auto-Login

1. **Auto-Login**: Ensure `autoLoginUser` is set to the active user (System Settings > Users & Groups > Automatically log in as) so headless reboots load the desktop and launch BetterDisplay.
2. **Power Management (`pmset`)**: Lock sleep timers off and keep network/Wake-on-LAN alive. If `sudo` requires a password, present this exact command to the user to run in Terminal (and remind them to `clear` if needed):

```bash
sudo pmset -a sleep 0 displaysleep 0 disksleep 0 powernap 1 womp 1 tcpkeepalive 1 autorestart 1
```

**Completion criterion**: `pmset -g` shows `sleep 0`, `displaysleep 0`, `disksleep 0`, `womp 1`, `tcpkeepalive 1`, `powernap 1`, `autorestart 1`.

---

## Step 3: Configure BetterDisplay Virtual Screen & HDMI Anti-Conflict

Verify BetterDisplay preferences (`defaults read pro.betterdisplay.BetterDisplay`):
1. **Launch at Login & Integration**: Ensure BetterDisplay launches at login and `integrationHTTP = 1` (port `55777`).
2. **Virtual Screen Association (Pro feature, prevents HDMI freeze)**:
   - Open BetterDisplay **Settings** > select the Virtual Screen (e.g., `虛擬 16:9` or `Virtual Display`) > **Association Settings (關聯設定)**:
     - Turn **ON**: *Connect virtual screen automatically when all associated displays are offline* (`enforceAssociatedDisconnect = 1`).
     - Keep **OFF**: *Connect virtual screen automatically* (`enforceAssociatedConnect = 0`), *Force mirror*, *Stream*, *Follow orientation*.
   - Under **Associated Displays (已關聯顯示器)**:
     - Click **Show currently disconnected** if the HDMI monitor is unplugged.
     - Toggle **ON** all physical HDMI/DP monitors (e.g., `SONY TV *30`).
     - Keep all iPads **OFF** (do not associate iPads).
     - When prompted *"Disconnect virtual screen now?"*, click **Disconnect (斷開)** — never click "Disable auto-connect".

**Completion criterion**: `defaults read pro.betterdisplay.BetterDisplay` shows `enforceAssociatedDisconnect@VirtualScreen:<id> = 1` and `associatedDisplays@VirtualScreen:<id>` lists the physical monitor(s).

---

## Step 4: Generate & Sign Anti-Conflict Apple Shortcuts

Run the bundled generator script to automatically query `<LocalHostName>.local:55777/get?sidecarList`, build mutual-exclusion `.shortcut` files for every detected iPad plus a disconnect-all shortcut, and sign them with `shortcuts sign --mode anyone`:

```bash
python3 scripts/generate_sidecar_shortcuts.py --output-dir ./shortcuts_out
```

- **Single-iPad Switching (Default)**: Each generated `連接_<Device>.shortcut` sends `sidecarConnected=off` to all other iPads, waits `1` second, then sends `sidecarConnected=on` to its own UUID via `http://<LocalHostName>.local:55777`.
- **Simultaneous Multi-iPad Output**: If the user explicitly needs 2 iPads displaying Mac content at the same time, explain the macOS 1-Sidecar limit and pair 1 Sidecar iPad with either macOS **Screen Sharing (VNC)** targeting a second BetterDisplay virtual screen, or **Universal Control** for seamless keyboard/mouse sharing.

Import the generated `.shortcut` files on the Mac (`open ./shortcuts_out/*.shortcut`) so iCloud syncs them to all iPads.

**Completion criterion**: `shortcuts list` includes the newly imported shortcuts, and `curl -s "http://<LocalHostName>.local:55777/get?sidecarList"` succeeds.

---

## Step 5: Final Verification

Confirm end-to-end readiness:
- Unplug physical HDMI → Virtual Screen reconnects automatically within 2–3 seconds.
- Plug in physical HDMI → Virtual Screen disconnects automatically without WindowServer freeze.
- Trigger iPad shortcut → Target iPad connects even if another iPad was previously active.

---

## Default Invocation Flow (When `/mac-ipad-headless-display` Is Called)

When the user invokes `/mac-ipad-headless-display` without specifying a setup task, **try connecting first** before running a full audit:

1. **Direct Connect Attempt**: Query `sidecarList` and immediately trigger `set?sidecarConnected=on` for the available target iPad (default to the user's primary/active iPad in `sidecarList`, or the one the user names).
   ```bash
   HOST="$(scutil --get LocalHostName).local"
   curl -s --max-time 3 "http://$HOST:55777/get?sidecarList"
   # Then for the target UUID (disconnecting other active iPads first if needed):
   curl -s -w "\nHTTP_CODE:%{http_code}\n" --max-time 8 "http://$HOST:55777/set?sidecarConnected=on&specifier=<UUID>"
   ```
2. **Verify**: Check `get?sidecarConnected&specifier=<UUID>` returns `on`.
   - If it succeeds (`HTTP 200` & `on`), report success immediately in one short line.
   - **If it fails** (empty `sidecarList`, `HTTP 403/404`, `Failed.`, or timeout), **automatically proceed** through the **Troubleshooting Playbook** below (Layers 1 → 6) to diagnose and fix the root cause, then retry the connection.

---

## Troubleshooting Playbook (Fast-Path Diagnostics)

When an iPad shortcut fails to connect, run checks **in this exact order** (each layer depends on the previous one):

### Layer 1: BetterDisplay Remote HTTP Access (v5.4+ Security Default)
- **Symptom**: iPad shortcut cannot reach `http://<LocalHostName>.local:55777`, LAN IPs give `Connection refused`, or even local `curl` with `Host: <LocalHostName>.local:55777` returns `HTTP 403 Forbidden.`.
- **Check**:
  ```bash
  defaults read pro.betterdisplay.BetterDisplay integrationHTTPAllowRemote 2>&1 || true
  lsof -i :55777
  curl -s -w "\nHTTP_CODE:%{http_code}\n" --max-time 3 "http://$(scutil --get LocalHostName).local:55777/get?proAvailable"
  ```
  - Healthy: `integrationHTTPAllowRemote` is `1`, `lsof` shows `TCP *:55777 (LISTEN)` (NOT `localhost:55777` only / `*:55777 (CLOSED)`), and `curl` returns `on` with `HTTP_CODE:200`.
- **Fix**:
  ```bash
  defaults write pro.betterdisplay.BetterDisplay integrationHTTPAllowRemote -bool true
  killall BetterDisplay && sleep 1 && open -a BetterDisplay
  ```
- **iPad-side verification**: Open `http://<LocalHostName>.local:55777/get?proAvailable` in iPad Safari — seeing `on` confirms network/mDNS/HTTP works.
  - *Note*: Apple's built-in **Shortcuts (捷徑)** app does **NOT** appear under iPadOS *Settings → Privacy & Security → Local Network* (this is normal, not an iPadOS version bug).

### Layer 2: iPad Radios & Handoff
- **Symptom**: Safari shows `on`, but `sidecarList` is empty (`0 device(s)`).
- **Check**:
  - Ensure **Airplane Mode is OFF** on the iPad (Airplane Mode with Wi-Fi manually re-enabled can still block Bluetooth / Sidecar discovery).
  - Verify **Wi-Fi**, **Bluetooth**, and **Handoff** (*Settings → General → AirPlay & Continuity → Handoff*) are ON, signed into the same Apple ID.
  - Confirm Mac Bluetooth/rapportd can see the iPad:
    ```bash
    system_profiler SPBluetoothDataType | grep -A 3 -i "iPad"
    ```

### Layer 3: Stuck `SidecarRelay` Daemon
- **Symptom**: iPad radios/Bluetooth/Handoff are ON and `rapportd` sees the iPad, yet `get?sidecarList` is empty and `com.apple.sidecar:core` logs `updateDevices(devices): returning 0 device(s) to caller: ()`. Normal `killall SidecarRelay` (`SIGTERM`) may be ignored (`Remaining transactions after SIGTERM: 0`).
- **Check**:
  ```bash
  curl -s "http://$(scutil --get LocalHostName).local:55777/get?sidecarList"
  /usr/bin/log show --last 2m --predicate 'process == "SidecarRelay" OR subsystem == "com.apple.sidecar"' --style compact | tail -n 20
  ```
- **Fix** (force-kill `SidecarRelay` so `launchd` respawns it, then restart BetterDisplay to rebind):
  ```bash
  killall -9 SidecarRelay
  sleep 3
  killall BetterDisplay && sleep 1 && open -a BetterDisplay
  sleep 4
  curl -s "http://$(scutil --get LocalHostName).local:55777/get?sidecarList"
  ```

### Layer 4: Headless Virtual Display Asleep (`Display Asleep: Yes`)
- **Symptom**: `integrationHTTPAllowRemote` is `1`, `sidecarList` **DOES** return the target iPad UUID, yet `set?sidecarConnected=on&specifier=<UUID>` returns **`Failed.` (`HTTP 404`)**. Often occurs after a macOS reboot/minor update: with no physical HDMI display and no active `PreventUserIdleDisplaySleep` assertion, `powerd` can turn off the virtual display ~60 seconds after boot even when `pmset displaysleep 0` is set.
- **Check**:
  ```bash
  system_profiler SPDisplaysDataType | grep -iE "Display Asleep|虛擬|iPad"
  pmset -g assertions | grep -E "PreventUserIdleDisplaySleep|caffeinate"
  ```
- **Quick Fix**:
  ```bash
  caffeinate -u -t 3
  ```
- **Permanent Fix**: Install `~/Library/LaunchAgents/local.keep-display-awake.plist` running `/usr/bin/caffeinate -d` (`RunAtLoad: true`, `KeepAlive: true`) so `PreventUserIdleDisplaySleep` stays `1` across reboots.

### Layer 5: Shortcut UUID / Action Sanity Check
- Verify each `.shortcut` uses `Get Contents of URL` (`is.workflow.actions.downloadurl`), matches `LocalHostName`, and uses the current `sidecarUUID` values from `defaults read pro.betterdisplay.BetterDisplay` (disconnecting other iPads first, waiting `1s`, then connecting the target UUID).

### Layer 6: `SidecarErrorDomain (-203)` / `(-102)` Handshake Error (Even When Layers 1–4 Pass)
- **Symptom**: All 4 checks pass (`integrationHTTPAllowRemote = 1`, `sidecarList` shows target iPad, `Display Asleep` is not set), yet the iPad shortcut displays **`Failed.`** inside Shortcuts.
- **Check**:
  ```bash
  /usr/bin/log show --last 3m --predicate 'process == "BetterDisplay" AND eventMessage CONTAINS[c] "sidecar"' --style compact | tail -n 20
  ```
  Look for:
  - `-[SidecarDisplayManager disconnectFromDevice:completion:]: SidecarErrorDomain (-102)` — occurs when Step 1 sends `sidecarConnected=off` to another iPad that is already offline/disconnected (harmless, returns HTTP `404`).
  - `-[SidecarDisplayManager connectToDevice:withConfig:completion:]: SidecarErrorDomain (-203)` — indicates a transient SidecarCore handshake / link failure (commonly triggered by **Airplane Mode left ON on the iPad**, iPad screen/radio transition, or calling `connect` immediately after a failed `disconnect` / AWDL hiccup).
- **Fix**:
  1. Ensure **Airplane Mode is OFF** on the iPad (even if Wi-Fi is toggled back on, Airplane Mode can destabilize Sidecar handshakes).
  2. Retry `set?sidecarConnected=on&specifier=<UUID>` directly from the Mac to verify whether the error is transient:
     ```bash
     curl -s -w "\nHTTP_CODE:%{http_code}\n" --max-time 8 "http://$(scutil --get LocalHostName).local:55777/set?sidecarConnected=on&specifier=<UUID>"
     ```
  3. If `-203` persists, toggle Wi-Fi & Bluetooth on both devices (or force-restart `SidecarRelay` via Layer 3).

---

## Continuous Self-Improvement Rule

Whenever a **new** connection failure mode is encountered and resolved during troubleshooting, you **must** automatically append a concise entry (Symptom, Check command, and Fix) to the **Troubleshooting Playbook** section (or a Known Issues log) in this `SKILL.md` so future diagnostics become faster and more complete.
