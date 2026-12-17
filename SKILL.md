# windows_computer_use

Control the user's own Windows PC (mouse, keyboard, screen) through the
local bridge (`windows_bridge.py`), exposed tailnet-only via Tailscale
Serve.

## Hard rules

- Bridge binds localhost only; expose ONLY with `tailscale serve`
  (tailnet-only). Never Tailscale Funnel, never port forwarding, never a
  public relay.
- Token auth on every request; the token lives in secure storage, never
  in chat, files, or logs. Typed text is never audit-logged.
- Coordinates normalized 0–1000 from the latest screenshot. Always
  screenshot → act → screenshot to verify. Never click blind from memory
  of a previous screen.
- Per-task authorization: only operate the PC when the user asked for
  that task in this conversation. Login, payment, posting, real-name
  entry, deletion, and sending messages from the user's accounts still
  need per-item confirmation. Never type passwords, codes, or seed
  phrases.
- Emergency stop: the user creates `~/.muse-bridge/STOP` or stops the
  bridge; all input then refuses (423). Respect it immediately.

## Client

`python3 bridge_client.py <cmd>` with `MUSE_WINDOWS_BRIDGE_URL` and
`MUSE_WINDOWS_BRIDGE_TOKEN` in the environment.
Commands: health, screenshot <out.jpg>, click, move, scroll, type, key.
