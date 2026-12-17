#!/usr/bin/env python3
"""Muse-side client for the Windows bridge.

Endpoint and token come from the environment so no secret lives in files:
  MUSE_WINDOWS_BRIDGE_URL    e.g. https://my-pc.tail1234.ts.net
  MUSE_WINDOWS_BRIDGE_TOKEN  the bridge token (via Secure Vault connector
                             once registered; env only for first test)

Usage:
  bridge_client.py health
  bridge_client.py screenshot <out.jpg>
  bridge_client.py click <x0-1000> <y0-1000> [--right] [--double]
  bridge_client.py move <x> <y>
  bridge_client.py scroll <x> <y> <delta>
  bridge_client.py type <text>
  bridge_client.py key <combo>        e.g. ctrl+s, alt+tab, enter
"""
import base64
import json
import os
import sys
import urllib.request

BASE = os.environ.get("MUSE_WINDOWS_BRIDGE_URL", "").rstrip("/")
TOKEN = os.environ.get("MUSE_WINDOWS_BRIDGE_TOKEN", "")


def call(method, path, payload=None):
    if not BASE or not TOKEN:
        sys.exit("set MUSE_WINDOWS_BRIDGE_URL and MUSE_WINDOWS_BRIDGE_TOKEN")
    req = urllib.request.Request(
        BASE + path, method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"X-Bridge-Token": TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main():
    cmd = sys.argv[1]
    if cmd == "health":
        print(json.dumps(call("GET", "/health")))
    elif cmd == "screenshot":
        out = sys.argv[2]
        res = call("GET", "/screenshot")
        with open(out, "wb") as f:
            f.write(base64.b64decode(res["image_jpeg_b64"]))
        print(f"saved {out} screen={res['screen_w']}x{res['screen_h']} coords=0-1000")
    elif cmd == "click":
        print(json.dumps(call("POST", "/click", {
            "x": int(sys.argv[2]), "y": int(sys.argv[3]),
            "button": "right" if "--right" in sys.argv else "left",
            "double": "--double" in sys.argv})))
    elif cmd == "move":
        print(json.dumps(call("POST", "/move",
                              {"x": int(sys.argv[2]), "y": int(sys.argv[3])})))
    elif cmd == "scroll":
        print(json.dumps(call("POST", "/scroll", {
            "x": int(sys.argv[2]), "y": int(sys.argv[3]),
            "delta": int(sys.argv[4])})))
    elif cmd == "type":
        print(json.dumps(call("POST", "/type", {"text": sys.argv[2]})))
    elif cmd == "key":
        print(json.dumps(call("POST", "/key", {"combo": sys.argv[2]})))
    else:
        sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
