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
