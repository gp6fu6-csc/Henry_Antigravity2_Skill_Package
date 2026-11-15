#!/usr/bin/env python3
"""
Generate and sign Apple Shortcuts (.shortcut) for headless Mac + multi-iPad Sidecar switching.

Queries BetterDisplay's local HTTP API (/get?sidecarList) and LocalHostName to build:
  1. One mutual-exclusion connect shortcut per iPad (disconnects other iPads -> waits 1s -> connects target UUID).
  2. One disconnect-all shortcut.

All shortcuts use mDNS (<LocalHostName>.local:55777) and background HTTP GET
(is.workflow.actions.downloadurl) to avoid DHCP IP drift, name/space bugs, and Safari tab clutter.
"""

import argparse
import os
import plistlib
import re
import subprocess
import sys
import urllib.request


def get_local_hostname() -> str:
    res = subprocess.run(
        ["scutil", "--get", "LocalHostName"],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def fetch_sidecar_devices(port: int) -> list[tuple[str, str]]:
    url = f"http://127.0.0.1:{port}/get?sidecarList"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            raw = resp.read().decode("utf-8").strip()
    except Exception as exc:
        print(f"Error: Failed to query BetterDisplay at {url}: {exc}", file=sys.stderr)
        print("Ensure BetterDisplay is running with HTTP integration enabled.", file=sys.stderr)
        sys.exit(1)

    devices: list[tuple[str, str]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or "," not in line:
            continue
        name_part, uuid_part = line.rsplit(",", 1)
        clean_name = re.sub(r"\s+", "_", name_part.strip())
        clean_uuid = uuid_part.strip()
        if clean_uuid:
            devices.append((clean_name, clean_uuid))

    if not devices:
        print(f"Error: No Sidecar devices returned from {url}. Output: {raw!r}", file=sys.stderr)
        sys.exit(1)
    return devices


def url_action(url: str) -> dict:
    return {
        "WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl",
        "WFWorkflowActionParameters": {
            "WFURL": url,
            "WFHTTPMethod": "GET",
        },
    }


def wait_action(seconds: int) -> dict:
    return {
        "WFWorkflowActionIdentifier": "is.workflow.actions.delay",
        "WFWorkflowActionParameters": {
            "WFDelayTime": seconds,
        },
    }


def build_and_sign_shortcut(filename_base: str, actions: list[dict], out_dir: str) -> str:
    plist = {
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowClientVersion": "2612.0.4",
        "WFWorkflowIcon": {
            "WFWorkflowIconStartColor": 4282601983,
            "WFWorkflowIconGlyphNumber": 59771,
        },
        "WFWorkflowTypes": ["NCWidget", "WatchKit"],
        "WFWorkflowInputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowActions": actions,
    }
    raw_path = os.path.join(out_dir, f".{filename_base}_unsigned.shortcut")
    signed_path = os.path.join(out_dir, f"{filename_base}.shortcut")
    with open(raw_path, "wb") as f:
        plistlib.dump(plist, f, fmt=plistlib.FMT_BINARY)

    res = subprocess.run(
        ["shortcuts", "sign", "--mode", "anyone", "--input", raw_path, "--output", signed_path],
        capture_output=True,
        text=True,
    )
    if os.path.exists(raw_path):
        os.remove(raw_path)

    if res.returncode != 0:
        print(f"Error signing {filename_base}: {res.stderr.strip()}", file=sys.stderr)
        sys.exit(res.returncode)
    return signed_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate BetterDisplay Sidecar switching shortcuts.")
    parser.add_argument("--port", type=int, default=55777, help="BetterDisplay HTTP port (default: 55777)")
    parser.add_argument("--output-dir", default=".", help="Directory to write signed .shortcut files")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    hostname = get_local_hostname()
    base_url = f"http://{hostname}.local:{args.port}"
    devices = fetch_sidecar_devices(args.port)

    print(f"Host: {base_url}")
    print(f"Detected {len(devices)} Sidecar device(s):")
    for name, uuid in devices:
        print(f"  - {name}: {uuid}")

    generated: list[str] = []
    for target_name, target_uuid in devices:
        actions: list[dict] = []
        others = [(n, u) for n, u in devices if u != target_uuid]
        for _, other_uuid in others:
            actions.append(url_action(f"{base_url}/set?sidecarConnected=off&specifier={other_uuid}"))
        if others:
            actions.append(wait_action(1))
        actions.append(url_action(f"{base_url}/set?sidecarConnected=on&specifier={target_uuid}"))

        out_path = build_and_sign_shortcut(f"連接_{target_name}", actions, args.output_dir)
        generated.append(out_path)

    disconnect_actions = [
        url_action(f"{base_url}/set?sidecarConnected=off&specifier={uuid}")
        for _, uuid in devices
    ]
    generated.append(build_and_sign_shortcut("中斷所有並行投影", disconnect_actions, args.output_dir))

    print("\nGenerated & signed shortcuts:")
    for path in generated:
        print(f"  {path}")


if __name__ == "__main__":
    main()
