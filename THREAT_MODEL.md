# Threat Model

This document specifies what Fluidus defends against, what it explicitly does not defend against, the assumptions it makes, and the residual risk that remains after the design as implemented. Version 1.1.0.

## Scope

Fluidus is a peer-to-peer end-to-end encrypted messenger. Its security properties are defined only for two or more peers running 1.1.0, on a network where peers can reach each other directly, on a device whose operating system is not compromised while the app is running.

## Assumptions

1. Ed25519, X25519, AES-256-GCM, HMAC-SHA256, HKDF-SHA256, PBKDF2, and Argon2id are secure. Provided by the `cryptography` and `argon2-cffi` libraries.

2. The PIN is not trivially guessable. Fluidus requires **all four** of lowercase, uppercase, digit, and symbol, plus at least **eight** distinct characters, plus no four-in-a-row repeats, plus no pattern that repeats three or more times. The PIN is at least 12 characters.

3. The group code is at least 12 characters. Peers sharing a group code are assumed to trust each other.

4. The operating system provides process isolation. A compromised OS or root process is out of scope.

5. The device is not physically accessible while the app is unlocked.

6. The system clock is roughly correct. Control frames carry timestamps validated against `REPLAY_WINDOW_SECONDS = 60` seconds on each side of `now`. Add-code proofs are validated against the current TOTP period and the previous one, giving an effective 120-second window for the proof itself. A system clock more than about 60 seconds off will cause valid frames to be rejected.

## Adversary capabilities

A1: Passive network observer. Sees all UDP and TCP traffic, cannot modify.

A2: Active network attacker. Can inject, modify, drop, delay, replay. Cannot break cryptographic primitives. Can MITM the first-contact handshake if in the path and if they know the 8-digit TOTP code.

A3: Database thief. Has the encrypted SQLite file and no PIN.

A4: Contact impersonator. Generates their own keys, has the group code, is on the network, attempts to add the victim as a contact while pretending to be a known peer.

A5: Brute-forcer. Has the database and guesses PINs or panic PINs offline. Also attempts to brute-force add codes online.

A6: Coercer. Has physical access and demands unlock. Wants the real conversation history.

A7: Unwanted peer. A known peer the user no longer wants to hear from.

## Defended against

### A1: Passive observer
- Message bodies: AES-256-GCM under per-session ratcheted keys.
- `reply_to` and `react_to` are now inside the encrypted payload (v1.1.0). Prior to 1.1.0 they were visible in the outer frame.
- Length hiding: 256-byte padding.
- No plaintext secret is present in any control frame. TOTP proofs are HMACs; signatures are Ed25519.

### A2: Active network attacker
- Every control frame is Ed25519-signed. Tampered, injected, or replayed frames fail verification.
- Chat messages are signed over sender name, counter, nonce, ciphertext, and reply/react ids. An attacker cannot forge, mutate, replay, reorder, or reattribute a message.
- Replay protection: `recv_counter` monotonic; any message at `counter <= recv_counter` is rejected.
- Chain-advance on send happens only after the peer's `OK` (or `replay`, which also means it landed). A lost response cannot desynchronize the sender.
- Per-contact asyncio lock serializes incoming message handling. Two concurrent connections cannot both accept the same `counter`.
- Session chains bind to both ephemeral public keys via HKDF salt, so any tampering with the handshake yields different chains and messages fail to decrypt.
- Add-code handshake requires an HMAC proof under the current TOTP code. An attacker without the code cannot produce a valid `ADD_REQUEST` or `ADD_ACCEPT`.

### A3: Database thief
- The entire SQLite database is encrypted under a random per-device master key wrapped with Argon2id(PIN).
- Every row is bound to its context via AAD: `contact:<name_hash>`, `message:<contact_id>:<row_id>`, `audit:<prev_hmac>`, `blocked:<name_hash>`, `pending_rotate:<name_hash>`. Ciphertext cannot be swapped between rows.
- The identity blob now includes `version` inside the encrypted payload; there is no plaintext version field outside the vault row's public `version` column.
- The panic password is stored as `v1:` + Base64 of `nonce || AES-GCM(Argon2id(pin, salt), 32-byte marker)` under AAD `fluidus-panic-v1`. No reversible path back to the PIN; no raw Argon2id output on disk.

### A4: Contact impersonator
- Key pinning: once a contact's Ed25519 key is stored, any add request or chat frame bearing a different key is rejected. The user must explicitly delete and re-add to change keys.
- TOTP gating: an impersonator without the current 8-digit code cannot produce a valid proof.
- Safety numbers: 60 digits, compared out-of-band. This is the only defence against a first-contact MITM who also knows the TOTP code.

### A5: Brute-forcer
- Argon2id (t=3, m=64 MiB, p=4) on both the PIN and the panic PIN.
- Exponential lockout: 30 s after 5 failures, 5 min after 10, 1 h after 20, 24 h after 50. Stored in the security table.
- Panic PIN stored as authenticated ciphertext, verified by running the full KDF and passing the GCM tag.
- Per-IP and per-name rate limits on `ADD_REQUEST` (0.5 s) and on `MESSAGE` (50 ms). Both are pruned by staleness, not cleared.
- Per-peer rate limit on `TYPING` (0.5 s).

### A6: Coercer
- Panic password wipes the DB, deletes WAL/SHM/journal, zeroes keys, and exits.
- The panic PIN and vault PIN both use Argon2id under per-database salts. The stored panic value is opaque ciphertext, so an attacker cannot tell from database inspection whether a panic PIN is configured.
- Panic PIN is checked only **after** the vault unlock fails, so a correct PIN never triggers panic wipe.

### A7: Unwanted peer
- Persistent block in the `blocked` table keyed by name hash, survives contact deletion.
- Refused in `_verify_peer_sig_no_touch` (used by every handler) and additionally in `_handle_add_request`, `_handle_add_accept`, `_handle_rotate`, `_handle_message`, `start_chat`, `send_chat_message`, `request_clear_all`.
- `_process_add_response` refuses to re-add a blocked contact.
- Blocking stops any active chat, clears chains and counters, drops queued outbox messages.
- `BLOCKED_LOCAL` and `UNBLOCKED_LOCAL` are written to the audit chain.

## Not defended against

- **Rooted or unlocked device while the app is running.** In-memory keys are readable.
- **Traffic analysis.** An observer sees when peers are online, how often they communicate, message sizes (bucketed to 256 bytes), and the outer `from_name`, `counter`, `type`, and `timestamp` fields. These are required for routing and ratcheting.
- **Compromised peer after decryption.** E2E protects transit; the plaintext on the recipient's device is the recipient's problem.
- **Nation-state adversaries with sustained access.**
- **Supply-chain compromise.**
- **Side-channel attacks.**
- **First-contact MITM without safety-number verification.** If an attacker is in the path during the very first handshake and knows the TOTP code, they can MITM. The mitigation is out-of-band safety-number comparison. There is no serverless design that eliminates this.
- **Independent audit.** Fluidus has not been audited.
- **Post-compromise security.** A device compromised during a session can read future messages in that session.
- **Denial of service.** A flood can degrade service. Rate limits reduce but do not eliminate this.
- **Blocked peer exfiltrating past data.**
- **Persistent metadata.** Even with `reply_to`/`react_to` encrypted, the outer frame still exposes `from_name`, `counter`, `type`, and `timestamp`. Hiding these requires a sealed-sender or cover-traffic design, which needs infrastructure Fluidus deliberately does not have.

## Residual risk

1. First-contact MITM without out-of-band verification.
2. Compromised peer device.
3. Weak user PIN (the minimum-strength check is a floor).
4. Traffic metadata (see above).
5. Clock skew beyond 60 s.
6. Best-effort secure deletion; use full-disk encryption.
7. Block is local; it does not notify the blocked peer.
8. Panic PIN verification is still a KDF operation — offline guessing is possible, at Argon2id cost.

## Cryptographic choices

- Ed25519 (signatures), X25519 (ECDH), AES-256-GCM (payloads and JSON blobs), HKDF-SHA256 (session chains), HMAC-SHA256 (ratchet and audit chain), Argon2id (PIN, panic PIN), PBKDF2-HMAC-SHA256 (group code).
- 256-byte padding on message bodies, hiding plaintext length up to the bucket boundary.
- Reply and reaction targets are now carried inside the encrypted payload and authenticated by the Ed25519 signature over the outer frame.

## Operational security notes

1. Back up `~/.fluidus/fluidus.db`.
2. **Compare safety numbers out-of-band (press V).** This is the only defence against first-contact MITM.
3. Use a strong PIN, or use `/changepin` to rotate.
4. Configure a panic password if at risk of coercion. It wipes, it does not decrypt a decoy vault.
5. Enable auto-lock (default 15 min).
6. Enable full-disk encryption.
7. Keep the system clock accurate (NTP).
8. Do not run Fluidus on a shared device.
9. Rotate keys if you suspect compromise (`/rotations` shows pending deliveries).
10. Block aggressively if harassed (`/block`).