<div align="center">

# Fluidus

**Serverless end-to-end encrypted messenger for your terminal.**

[![PyPI](https://img.shields.io/pypi/v/fluidus?color=blue&style=flat-square)](https://pypi.org/project/fluidus/)
[![Python](https://img.shields.io/pypi/pyversions/fluidus?style=flat-square)](https://pypi.org/project/fluidus/)
[![License](https://img.shields.io/badge/license-AGPL--3.0-green?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-linux%20%7C%20macos%20%7C%20windows%20%7C%20termux-lightgrey?style=flat-square)]()

No accounts. No servers. No telemetry. Just encrypted conversation over your local network.

</div>

---

## Why Fluidus

Fluidus is a peer-to-peer messenger that runs entirely in your terminal. It finds other peers on your local network over UDP broadcast, connects to them directly over TCP, and encrypts every message end-to-end with per-session X25519 ECDH and a symmetric hash ratchet. Your local history is encrypted at rest under a random per-device master key, wrapped with Argon2id.

There is no backend. There is no cloud. Nothing leaves your machine except the frames you send to your peers.

## Features

| | |
|---|---|
| **End-to-end encryption** | X25519 ECDH for session setup, AES-256-GCM for payloads |
| **Forward secrecy** | HMAC-SHA256 ratchet per session; old chain keys are erased |
| **Encrypted at rest** | SQLite encrypted under a random master key, wrapped with Argon2id(PIN) |
| **Serverless discovery** | UDP broadcast with rotating TOTP-derived code tags |
| **Works across overlays** | Add peers by IP on Tailscale, WireGuard, ZeroTier |
| **Persistent blocking** | Blocked peers survive contact deletion and cannot re-add |
| **Tamper-evident audit log** | HMAC-chained security events inside the encrypted database |
| **Panic password** | A secondary password that wipes the database on demand |
| **PIN lockout** | Exponential backoff on repeated failed unlock attempts |
| **Cross-platform notifications** | Linux, macOS, Windows, Termux |

## Install

```bash
pip install fluidus
```

Verify:

```bash
fluidus --version
```

Requires **Python 3.9+**.

## Quick Start

```bash
fluidus
```

On first launch you will be asked for:

1. **Display name** — shown to peers.
2. **Group code** — a shared secret (12+ characters) that gates discovery. Peers with the same code can find and add each other.
3. **PIN** — a strong password (12+ characters, mixed case, digit, symbol) that unlocks your local database.

Then you are inside. Press `?` at any time for the full command list.

### Add a contact

1. On the peer's machine, press `Ctrl+Z` to show their 8-digit add code.
2. On your machine, type that code into the "Add by 8-digit code" field.

For routed overlays (Tailscale, WireGuard, ZeroTier), press `I` and enter the peer's IP, port, and code.

### Start a chat

1. Select the contact in the sidebar.
2. Press `S` to send a chat request.
3. The peer presses `Y` to accept.

### Verify (important)

Press `V` on a contact, then compare the 60-digit safety number out-of-band — over a call, in person, or on any channel you already trust. This is the only defence against a first-contact man-in-the-middle. Mark the contact as verified when the numbers match.

## Security

Fluidus uses **Ed25519**, **X25519**, **AES-256-GCM**, **HKDF-SHA256**, **HMAC-SHA256**, **PBKDF2-HMAC-SHA256**, and **Argon2id**. Message bodies are padded to 256-byte blocks. Reply and reaction targets are carried inside the encrypted payload. Database rows are bound to their context via AAD, so ciphertexts cannot be swapped between rows.

The panic password is stored as authenticated ciphertext, not a hash. Verifying it requires running the full Argon2id KDF and passing the AES-GCM authentication tag.

**Fluidus protects you from:** passive observers, active attackers without keys, replay, database theft, offline PIN brute-force, and unwanted peers.

**Fluidus does not protect you from:** a rooted device while unlocked, traffic analysis, a compromised peer, or a first-contact man-in-the-middle without out-of-band verification.

Fluidus has **not** been independently audited. Do not rely on it for communication where a compromise would cause serious harm.

See [`THREAT_MODEL.md`](THREAT_MODEL.md) for the full analysis, and [`SECURITY.md`](SECURITY.md) for reporting and known limitations.

## Storage

| Path | Purpose |
|---|---|
| `~/.fluidus/` | Base directory, mode `0700` |
| `~/.fluidus/fluidus.db` | Encrypted SQLite database, mode `0600` |

| Port | Protocol | Purpose |
|---|---|---|
| `50505/udp` | UDP broadcast | Peer discovery |
| `50510-50600/tcp` | TCP | Control and message frames |

To back up Fluidus, copy `~/.fluidus/fluidus.db` (and the `-wal` / `-shm` files while the app is running) to a secure location. The backup is useless without the PIN.

## Commands

| Key | Action |
|---|---|
| `M` | Open menu |
| `?` | Help |
| `Ctrl+Z` | Show add code |
| `Ctrl+F` | Search all messages |
| `Ctrl+L` | Lock |
| `Ctrl+Q` | Quit |
| `S` / `Y` / `X` | Start / accept / reject chat |
| `V` | Verify contact |
| `T` | Stop chat |
| `PageUp` | Load older messages |

Slash commands (`/help`, `/find`, `/reply`, `/react`, `/block`, `/unblock`, `/changepin`, `/rotations`) are listed inside the app.

## Development

```bash
git clone https://github.com/fluidus-app/fluidus.git
cd fluidus
python -m pip install -e ".[test]"
pytest
```

Pull requests are welcome. Open an issue before a large change so the design can be discussed. For anything security-related, see [`SECURITY.md`](SECURITY.md).

## License

Fluidus is licensed under the **GNU Affero General Public License v3.0 or later** (AGPL-3.0-or-later).

You are free to use, study, modify, and share Fluidus. If you run a modified version as a network service, the AGPL requires you to publish your changes. See [`LICENSE`](LICENSE) for the full terms.

This is how Fluidus is designed to stay free for everyone, including the people who come after you.
---

<div align="center">
<sub>Fluidus is provided as-is, without warranty of any kind. Review the threat model before relying on it for sensitive communication.</sub>
</div>
