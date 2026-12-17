#!/usr/bin/env python3
"""Muse Windows Bridge — runs on your own Windows PC.

Lets Muse (cloud) see the screen and send mouse/keyboard input through a
token-authenticated HTTP service bound to 127.0.0.1 only. Expose it to Muse
exclusively via Tailscale Serve (tailnet-only HTTPS), never via a public
port or Funnel.

Safety model:
- Binds 127.0.0.1 only; no LAN/public listener.
- Every request needs header X-Bridge-Token matching the local token file
  (~/.muse-bridge/token, generated on first run, never printed in full
  after creation except once for setup).
- Coordinates are normalized 0-1000 so Muse cannot address off-screen.
- Every action is appended to ~/.muse-bridge/audit.jsonl.
- Emergency stop: create ~/.muse-bridge/STOP or press Ctrl+C; all input
  endpoints then refuse with 423.
- Rate limit: max 30 actions/minute.

Requires on Windows: Python 3.10+, `pip install mss Pillow`.
Input uses ctypes SendInput (no extra deps).
"""
import base64
import ctypes
import hashlib
import hmac
import io
import json
import os
import secrets
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path.home() / ".muse-bridge"
TOKEN_FILE = HOME / "token"
AUDIT_FILE = HOME / "audit.jsonl"
STOP_FILE = HOME / "STOP"
PORT = int(os.environ.get("MUSE_BRIDGE_PORT", "8765"))
IS_WINDOWS = sys.platform.startswith("win")

_action_times = []


def load_token() -> str:
    HOME.mkdir(parents=True, exist_ok=True)
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    token = secrets.token_urlsafe(32)
    TOKEN_FILE.write_text(token)
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    print("=" * 60)
    print("First run: bridge token created. Copy it into Muse's")
    print("secure entry when asked. It will not be shown again.")
    print(token)
    print("=" * 60)
    return token


TOKEN = load_token()


def audit(action: str, detail: dict, ok: bool) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "action": action,
           "ok": ok, "detail": detail}
    with AUDIT_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def rate_ok() -> bool:
    now = time.time()
    _action_times[:] = [t for t in _action_times if now - t < 60]
    if len(_action_times) >= 30:
        return False
    _action_times.append(now)
    return True


# ---------- Windows input via SendInput ----------
if IS_WINDOWS:
    user32 = ctypes.windll.user32

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                    ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]
        _anonymous_ = ("u",)
        _fields_ = [("type", ctypes.c_ulong), ("u", _U)]

    MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE = 0x0001, 0x8000
    MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
    MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
    MOUSEEVENTF_WHEEL = 0x0800
    KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004

    def screen_size():
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    def send_mouse(flags, x_norm=None, y_norm=None, data=0):
        dx = dy = 0
        if x_norm is not None:
            dx = int(x_norm / 1000 * 65535)
            dy = int(y_norm / 1000 * 65535)
            flags |= MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
        inp = INPUT(type=0)
        inp.mi = MOUSEINPUT(dx, dy, data, flags, 0, None)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def send_key(vk=None, unicode_char=None, up=False):
        flags = KEYEVENTF_KEYUP if up else 0
        if unicode_char is not None:
            flags |= KEYEVENTF_UNICODE
            inp = INPUT(type=1)
            inp.ki = KEYBDINPUT(0, ord(unicode_char), flags, 0, None)
        else:
            inp = INPUT(type=1)
            inp.ki = KEYBDINPUT(vk, 0, flags, 0, None)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    VK = {"enter": 0x0D, "esc": 0x1B, "tab": 0x09, "space": 0x20,
          "backspace": 0x08, "delete": 0x2E, "up": 0x26, "down": 0x28,
          "left": 0x25, "right": 0x27, "home": 0x24, "end": 0x23,
          "pageup": 0x21, "pagedown": 0x22, "ctrl": 0x11, "alt": 0x12,
          "shift": 0x10, "win": 0x5B}
    VK.update({f"f{i}": 0x70 + i - 1 for i in range(1, 13)})

    def do_click(x, y, button="left", double=False):
        down, up = ((MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP) if button == "left"
                    else (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP))
        for _ in range(2 if double else 1):
            send_mouse(down, x, y)
            time.sleep(0.05)
            send_mouse(up, x, y)
            time.sleep(0.08)

    def do_type(text):
        for ch in text:
            if ch == "\n":
                send_key(vk=VK["enter"]); send_key(vk=VK["enter"], up=True)
            else:
                send_key(unicode_char=ch); send_key(unicode_char=ch, up=True)
            time.sleep(0.01)

    def do_key(combo):
        parts = [p.strip().lower() for p in combo.split("+")]
        vks = []
        for p in parts:
            if p in VK:
                vks.append(VK[p])
            elif len(p) == 1:
                vks.append(user32.VkKeyScanW(ord(p)) & 0xFF)
            else:
                raise ValueError(f"unknown key: {p}")
        for vk in vks:
            send_key(vk=vk)
        time.sleep(0.05)
        for vk in reversed(vks):
            send_key(vk=vk, up=True)

    def do_screenshot(max_width=1280, quality=70):
        import mss
        from PIL import Image
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1])  # primary monitor
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        w, h = img.size
        if w > max_width:
            img = img.resize((max_width, int(h * max_width / w)))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return base64.b64encode(buf.getvalue()).decode(), w, h


def clamp(v):
    return max(0, min(1000, int(v)))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep console quiet; audit file is the log
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self):
        given = self.headers.get("X-Bridge-Token", "")
        return hmac.compare_digest(
            hashlib.sha256(given.encode()).hexdigest(),
            hashlib.sha256(TOKEN.encode()).hexdigest())

    def _guard(self):
        if not self._authed():
            self._send(401, {"error": "bad token"})
            return False
        if STOP_FILE.exists():
            self._send(423, {"error": "emergency stop active; delete ~/.muse-bridge/STOP to resume"})
            return False
        if not IS_WINDOWS:
            self._send(501, {"error": "bridge input/screenshot requires Windows"})
            return False
        if not rate_ok():
            self._send(429, {"error": "rate limit 30/min"})
            return False
        return True

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "windows": IS_WINDOWS,
                             "stopped": STOP_FILE.exists()})
            return
        if self.path == "/screenshot":
            if not self._guard():
                return
            try:
                b64, w, h = do_screenshot()
                audit("screenshot", {"w": w, "h": h}, True)
                self._send(200, {"image_jpeg_b64": b64, "screen_w": w, "screen_h": h,
                                 "coords": "normalized 0-1000"})
            except Exception as e:
                audit("screenshot", {"error": str(e)}, False)
                self._send(500, {"error": str(e)})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._guard():
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            self._send(400, {"error": "bad json"})
            return
        action = self.path.lstrip("/")
        try:
            if action == "click":
                do_click(clamp(data["x"]), clamp(data["y"]),
                         data.get("button", "left"), bool(data.get("double")))
            elif action == "move":
                send_mouse(0, clamp(data["x"]), clamp(data["y"]))
            elif action == "scroll":
                send_mouse(0, clamp(data["x"]), clamp(data["y"]))
                send_mouse(MOUSEEVENTF_WHEEL, data=int(data.get("delta", -3)) * 120)
            elif action == "type":
                text = str(data["text"])[:2000]
                do_type(text)
                data = {"text_len": len(text)}  # never log typed content
            elif action == "key":
                do_key(str(data["combo"]))
            else:
                self._send(404, {"error": "unknown action"})
                return
            audit(action, data, True)
            self._send(200, {"ok": True, "action": action})
        except Exception as e:
            audit(action, {"error": str(e)}, False)
            self._send(500, {"error": str(e)})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Muse Windows Bridge on http://127.0.0.1:{PORT} (localhost only)")
    print("Expose ONLY via Tailscale Serve. Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
