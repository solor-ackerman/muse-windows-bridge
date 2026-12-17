# muse-windows-bridge

Let [Muse](https://muse.ai) (Meta's personal AI agent) see your Windows
screen and send mouse/keyboard input — through a small bridge program on
your own PC, reachable only over your private Tailscale network.

Unofficial community project. Not made or endorsed by Meta.

## How it works

```
Muse (cloud) → Tailscale (private) → tailscale serve → bridge 127.0.0.1:8765
             → screenshot (mss) / mouse+keyboard (SendInput)
```

- `windows_bridge.py` runs on your Windows PC. It binds **127.0.0.1 only**
  and requires a token on every request.
- `bridge_client.py` runs on the Muse side and calls the bridge.
- `SKILL.md` teaches Muse the operating rules (screenshot → act →
  screenshot, per-task authorization, emergency stop).

## Security model

- **No public exposure.** Expose the bridge only with `tailscale serve`
  (tailnet-only HTTPS). Never use Tailscale Funnel or router port
  forwarding.
- **Token auth.** A random token is generated on first run and stored in
  `~/.muse-bridge/token`. Every request must present it. Give it to Muse
  through secure entry, never in chat.
- **Audit log.** Every action is appended to `~/.muse-bridge/audit.jsonl`.
  Typed text is logged by length only, never content.
- **Emergency stop.** Close the bridge window, or create
  `~/.muse-bridge/STOP` — all input is then refused.
- **Rate limit.** Max 30 actions/minute, enforced bridge-side.
- **Normalized coordinates.** Muse addresses the screen in 0–1000
  coordinates from the latest screenshot; it cannot click off-screen.
- The bridge never types passwords for you and has no shell/command
  endpoint — only screenshot, click, move, scroll, type, and key combos.

## Setup

On your Windows PC:

1. Install Python 3.10+ (check "Add python.exe to PATH") and
   [Tailscale](https://tailscale.com/download); log in to Tailscale.
2. `pip install mss Pillow`
3. `python windows_bridge.py` — copy the one-time token it prints.
4. In another terminal: `tailscale serve --bg 8765`, then
   `tailscale serve status` to get your `https://<pc>.<tailnet>.ts.net`
   address.
5. Tell Muse the address and enter the token via secure entry.

## Client usage

```bash
export MUSE_WINDOWS_BRIDGE_URL=https://my-pc.tail1234.ts.net
export MUSE_WINDOWS_BRIDGE_TOKEN=<token>
python3 bridge_client.py health
python3 bridge_client.py screenshot screen.jpg
python3 bridge_client.py click 500 500
python3 bridge_client.py type "hello"
python3 bridge_client.py key ctrl+s
```

## Status

Bridge and client are written and auth-tested; Windows screenshot/input
paths need a first run on a real Windows PC to verify end to end.
Issues and PRs welcome.

## License

MIT
