# Security Policy

Fluidus is a best-effort privacy tool. It is designed to protect what it can, but no software is 100% secure, and Fluidus is no exception. This document describes what Fluidus does, what it does not do, and what you should expect. It is not a guarantee of security.

If you use Fluidus for something where a compromise would cause serious harm, do not rely on it alone. Use it as one layer among several, and read [`THREAT_MODEL.md`](THREAT_MODEL.md) before making any decision.

---

## What This Is, and What It Is Not

Fluidus is a terminal messenger built by a single developer. It uses standard cryptographic primitives (Ed25519, X25519, AES-256-GCM, Argon2id) correctly, and its design is documented. That is a real security property, and it is more than most hobby projects offer.

But:

- **It has not been audited.** No third party has reviewed the code for subtle flaws.
- **It is written by one person.** There is no security team, no fuzzing infrastructure, and no formal verification.
- **No security is perfect.** Not Fluidus, not Signal, not anything. Every tool has limitations, and many tools have had serious bugs found years after they were considered mature.

Use Fluidus for what it can protect. Do not assume it protects against threats it does not cover. The honest limits are in the Known Limitations section below and in the threat model.

---

## Supported Versions

Only the latest minor release receives fixes.

| Version | Supported |
|---|---|
| 1.1.x | ✅ Active |
| 1.0.x | ❌ End of life |
| < 1.0 | ❌ End of life |

If you are on an unsupported version and believe you found a vulnerability, upgrade first. If it reproduces on the current release, it is in scope.

---

## Reporting a Vulnerability

**Do not open a public issue for security problems.**

Preferred channel: [GitHub private vulnerability reporting](https://github.com/fluidus-app/fluidus/security/advisories/new).

If that is unavailable, open a normal issue that says only *"I believe I have found a security vulnerability. Please contact me at [your contact] so I can share details privately."* Do not include technical details, reproduction steps, or exploit code in the public issue.

When you report, include:

- A description of the issue and its security impact.
- Steps to reproduce, or a minimal proof of concept.
- Affected version (`fluidus --version`), operating system, and Python version.
- Whether the issue requires network access, a local account, or physical access.
- Any suggested remediation, if you have one.

Please do not include working exploit code in the initial report. Describe the class of vulnerability and its impact. If more detail is needed, you will be asked.

There is **no bug bounty** and **no financial reward**. Report privately, describe the issue, and that is enough.

---

## Response Timeline

This is a volunteer project run by one person. The following are best-effort, not promises.

| Step | Target |
|---|---|
| Initial acknowledgment | Within 7 days, best effort |
| Triage and severity assessment | Within 14 days, best effort |
| Fix or mitigation for critical issues | As soon as practical, no fixed deadline |
| Public disclosure | Coordinated with the reporter, after a fix is released |

If you do not hear back within 14 days, please follow up. Silence almost always means the message was missed, not that it was ignored. There are no service-level guarantees, and no penalty for a report that goes unanswered beyond the follow-up.

If a critical issue is found and confirmed, it will be fixed and released as soon as possible. If a fix takes longer than expected, that will be communicated in the issue or advisory.

---

## Scope

### In scope

- The cryptographic protocol: key derivation, session setup, ratchet, signatures, encryption.
- Network handlers: message, control frame, and discovery handling.
- Database encryption, PIN lockout, panic password, and audit chain.
- The persistent blocklist and its bypass resistance.
- Authentication of peers, contacts, and frames.
- Denial-of-service vectors trivially exploitable from a single peer.
- Metadata leakage beyond what the threat model already documents as out of scope.

### Out of scope

These are documented limitations, not bugs. Reports about them will be closed.

- **Rooted or unlocked device while the app is running.** In-memory keys are readable by design once unlocked.
- **Traffic analysis.** An observer can see who is talking, when, and how often. See the threat model.
- **First-contact MITM without out-of-band verification.** This is inherent to any serverless P2P design. The mitigation is safety-number comparison.
- **Compromised peer after decryption.** E2E protects transit; plaintext on the recipient's device is the recipient's problem.
- **Supply-chain compromise** of Python, `cryptography`, or `argon2-cffi`.
- **Side-channel attacks** on CPU or memory (Spectre-class, power analysis, EM emanation).
- **Nation-state adversaries** with sustained, targeted access.
- **Physical coercion.** The panic password mitigates this; nothing eliminates it.
- **Missing features** listed as non-goals in the threat model.
- **Denial of service** from a flood that any reasonable service would also fail under.
- **Issues in dependencies** not exploitable through Fluidus. Report those upstream.

If you are unsure whether something is in scope, report it privately. It is better to be told "that is expected behaviour" than to have a real issue go unreported.

---

## What MITM Can and Cannot Do

Summary only. The full analysis is in [`THREAT_MODEL.md`](THREAT_MODEL.md).

An attacker on the network path **cannot**:

- Read, modify, forge, replay, reorder, or reattribute any message.
- Inject, modify, or replay any control frame.
- Impersonate a known contact mid-session.
- Inject their own ephemeral key into a chat handshake.
- See which message you replied to or reacted to (encrypted payload as of 1.1.0).
- Create a valid add request without the current 8-digit TOTP code.

An attacker on the network path **can still**:

- See that two peers are communicating, and how often.
- See the outer frame fields `from_name`, `counter`, `type`, and `timestamp`. These are required for routing and ratcheting and are not hidden.
- Approximate message sizes, bucketed to 256 bytes.
- Attempt a first-contact MITM if they are in the path during the very first handshake **and** know the 8-digit TOTP code.

The only defence against that last case is out-of-band safety-number comparison. Press `V` on a contact, read the 60-digit number over a channel you already trust, and mark verified. This is the same model Signal and WhatsApp use. Any claim that a serverless P2P messenger eliminates first-contact MITM is false.

---

## Security Properties

### Message confidentiality

Every message body is encrypted with AES-256-GCM under a per-session ratcheted key. The key for message *n* cannot be derived from any earlier key, and the key for message *n+1* cannot be derived from message *n*'s key. This provides forward secrecy within a session.

### Message integrity

Every message is signed with the sender's Ed25519 long-term key over the sender name, counter, nonce, ciphertext, and reply and reaction targets. Tampering with any of those fields invalidates the signature.

### Replay protection

The receiver tracks `recv_counter` and rejects any message with `counter <= recv_counter`. Incoming messages are serialized per contact with an asyncio lock, so two concurrent connections cannot both accept the same counter. The chain advances per counter, so out-of-order delivery is rejected.

### Session integrity

Session chains are derived from the X25519 shared secret and both ephemeral public keys via HKDF. If an attacker tampers with either ephemeral key during the handshake, the two sides derive different chains and every subsequent message fails to decrypt.

### At-rest confidentiality

The SQLite database is encrypted under a random per-device master key. The master key is stored in the vault table, wrapped with Argon2id(PIN). Every encrypted row is bound to its context via AAD:

- `contact:<name_hash>` for contacts
- `message:<contact_id>:<row_id>` for messages
- `audit:<prev_hmac>` for audit entries
- `blocked:<name_hash>` for blocklist entries
- `pending_rotate:<name_hash>` for queued rotations

Ciphertexts cannot be swapped between rows. The identity blob carries an encrypted `version` field; there is no plaintext version metadata outside the public vault row.

### Panic password

The panic password is stored as `v1:` + Base64 of `nonce || AES-256-GCM(Argon2id(pin, salt), 32-byte marker)`, authenticated under AAD `fluidus-panic-v1`. There is no reversible path back to the PIN, and no raw Argon2id output is written to disk. Verifying a candidate requires running the full Argon2id KDF and passing the GCM authentication tag. The panic PIN is checked **only after** the vault unlock fails, so a correct PIN never triggers a wipe.

### Persistent block

A blocked peer is refused at every handler entry point, including `_verify_peer_sig_no_touch`, which every signed handler uses. The block survives contact deletion because it is stored in a separate `blocked` table keyed by name hash. Re-adding a blocked peer is refused by `_process_add_response`.

### Audit chain

Security events are appended to a hash chain. Each entry's HMAC covers the previous entry's HMAC, so deleting or reordering entries invalidates the chain from that point onwards. The chain is encrypted under the master key with AAD bound to the previous HMAC.

### Rate limits and lockout

- **PIN lockout:** 30 seconds after 5 failures, 5 minutes after 10, 1 hour after 20, 24 hours after 50. Persisted in the security table and survives restart.
- **Add request rate limit:** 0.5 seconds per source IP and per claimed name.
- **Message rate limit:** 50 milliseconds per source IP and per sender name.
- **Typing rate limit:** 0.5 seconds per sender.

All rate-limit tables are pruned by staleness, not cleared, so a flood cannot reset the limits by triggering a prune.

---

## Cryptographic Design

| Primitive | Purpose | Where |
|---|---|---|
| Ed25519 | Long-term identity, frame signatures | `crypto.py` |
| X25519 | Per-session ephemeral ECDH | `crypto.py` |
| AES-256-GCM | Message payloads, database rows, panic marker | `crypto.py`, `database.py` |
| HKDF-SHA256 | Session chain derivation | `crypto.py` |
| HMAC-SHA256 | Ratchet step, message key, audit chain | `crypto.py`, `database.py` |
| Argon2id | PIN and panic PIN KDF | `crypto.py` |
| PBKDF2-HMAC-SHA256 | Group code derivation | `crypto.py` |
| SHA-256 | Safety numbers, name hashing | `crypto.py` |

Message bodies are padded to 256-byte blocks to hide plaintext length up to the bucket boundary. The padded plaintext is a JSON object with `_v: 2`, `text`, `reply_to`, and `react_to`. The outer JSON frame carries only `type`, `from_name`, `counter`, `nonce`, `ciphertext`, and `signature`.

The X25519 session derives 64 bytes via HKDF, with the salt set to the concatenation of both ephemeral public keys in sorted order. The first 32 bytes are one direction's chain, the second 32 bytes the other. The two peers derive the same value, and each uses a different half for sending.

---

## Known Limitations

These are documented, deliberate limitations. They are not vulnerabilities.

- **No post-compromise security.** The symmetric hash ratchet provides forward secrecy within a session. A device compromised while a session is active can read future messages in that session.
- **No metadata resistance.** An observer can see who is talking, when, and how often.
- **No decoy vault.** The panic password wipes the database. It does not open a fake conversation history.
- **Best-effort secure deletion.** SQLite overwrites deleted pages with `secure_delete=ON`, but the underlying storage may retain old data. Use full-disk encryption.
- **Blocking is local.** A blocked peer is refused on this device. Other peers on the network are unaffected.
- **No independent audit.** Fluidus has not been audited by a third party. Do not rely on it for communication where a compromise would cause serious harm.

Beyond these, no software can guarantee perfect security. Assume Fluidus will not protect you against threats outside the threat model, and assume some subtle bugs may exist that have not been found yet.

---

## Operational Recommendations

If you rely on Fluidus for sensitive communication:

1. **Compare safety numbers out-of-band.** Press `V`, read the 60-digit number over a channel you already trust, and mark verified. This is the single most important step.
2. **Use a strong PIN.** The minimum is 12 characters with all four character classes. A randomly generated password or a diceware passphrase is better.
3. **Configure a panic password if you are at risk of coercion.** It wipes the database; it does not decrypt a decoy vault.
4. **Enable auto-lock.** The default is 15 minutes.
5. **Enable full-disk encryption.** The database is encrypted, but WAL, SHM, swap, and filesystem journal files may contain fragments.
6. **Keep the system clock accurate.** A clock more than about 60 seconds off will cause valid frames to be rejected as stale.
7. **Back up `~/.fluidus/fluidus.db`.** The backup is useless without the PIN, but losing it is unrecoverable.
8. **Do not run Fluidus on a shared device.**
9. **Rotate keys if you suspect compromise.** Use the Rotate Keys menu action; check pending deliveries with `/rotations`.
10. **Block aggressively if harassed.** `/block` refuses the peer on this device and records the event in the audit chain.

---

## Disclosure Policy

Fluidus follows coordinated disclosure. When a report is accepted:

- The fix is released before the details are made public, unless the issue is already publicly known or being actively exploited.
- If the issue is not fixed within 90 days of acknowledgment, the reporter is free to disclose.
- There is no formal credit or reward process. If you want to be named in the fix commit, say so; otherwise the fix will just be a normal commit.

Reports that are out of scope are closed with a reference to the corresponding section of this document or of [`THREAT_MODEL.md`](THREAT_MODEL.md).

---

## Contact

- Private vulnerability reporting: [GitHub security advisories](https://github.com/fluidus-app/fluidus/security/advisories/new)
- Everything else: open a regular issue