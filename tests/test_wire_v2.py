import asyncio
import base64
import json
import os
import time

from src.crypto import (
    aes_gcm_encrypt,
    chain_advance,
    chain_message_key,
    ed_public_to_bytes,
    generate_ed25519_private,
    pad_message,
    sign_bytes,
    unpad_message,
    x25519_generate,
)
from src.database import Database
from src.tui import FluidusApp


def _setup_db(db_path):
    db = Database(db_path)
    db.create_identity(
        name="alice",
        master=os.urandom(32),
        group_key=os.urandom(32),
        ed_private_hex="00" * 32,
        ed_public_hex="11" * 32,
        totp_secret_hex="22" * 20,
        tcp_port=50510,
        x25519_private_hex="33" * 32,
        x25519_public_hex="44" * 32,
    )
    db.set_notifications_enabled(False)
    return db


class _App:
    def __init__(self, db):
        self.db = db
        self.user_name = "alice"
        self.ed_private = generate_ed25519_private()
        self.ed_public = self.ed_private.public_key()
        self.x25519_private = x25519_generate()
        self.x25519_public = self.x25519_private.public_key()
        self.tcp_port = 50510
        self.totp_secret = os.urandom(20)
        self.screen = None
        self._last_heard = {}
        self._peer_offline = {}
        self._peer_typing = {}
        self._last_activity = {}
        self._add_attempts = {}
        self._name_attempts = {}
        self._msg_attempts = {}
        self._msg_attempts_by_name = {}
        self._last_typing_seen = {}
        self._pending_rotates = {}
        self._presence_success = {}
        self._presence_fail = {}
        self._last_typing_sent = {}
        self._outbox = {}
        self._contact_locks = {}
        self._msg_locks = {}
        self._unverified_warned = set()
        self.notifications = []

    def notify(self, msg, **kw):
        self.notifications.append(msg)

    def _touch_activity(self, name):
        pass

    def _refresh_main(self):
        pass

    def _refresh_visible_messages(self):
        pass

    def _audit(self, *a, **k):
        pass

    def _resolve_peer_address(self, contact):
        return ("127.0.0.1", 50510)

    def _is_currently_viewing(self, contact_name):
        return False

    async def _deferred_refresh(self, contact_name):
        return None


_App._valid_name = FluidusApp._valid_name
_App._valid_hex = FluidusApp._valid_hex
_App._valid_timestamp = FluidusApp._valid_timestamp
_App._check_signed = FluidusApp._check_signed
_App._signed = FluidusApp._signed
_App._prune_dict = FluidusApp._prune_dict
_App._apply_peer_ip = FluidusApp._apply_peer_ip
_App._touch_heard = FluidusApp._touch_heard
_App._mark_offline = FluidusApp._mark_offline
_App._verify_peer_sig_no_touch = FluidusApp._verify_peer_sig_no_touch
_App._verify_peer_sig = FluidusApp._verify_peer_sig
_App._handle_message = FluidusApp._handle_message


def _register_bob(db, peer_sk, recv_chain):
    ed_hex = ed_public_to_bytes(peer_sk.public_key()).hex()
    db.upsert_contact("bob", "10.0.0.5", 50520, ed_hex, "bb" * 32)
    db.set_contact_state(
        "bob",
        chat_started=1,
        session_established=1,
        pending=0,
        send_chain_key_hex="00" * 32,
        recv_chain_key_hex=recv_chain.hex(),
        send_counter=0,
        recv_counter=0,
    )


def _build_v2(peer_sk, from_name, counter, recv_chain, text="hi", reply_to=0, react_to=0):
    chain_at = recv_chain
    for _ in range(counter - 1):
        chain_at = chain_advance(chain_at)
    msg_key = chain_message_key(chain_at)
    nonce = os.urandom(12)
    aad = f"{from_name}:{counter}".encode("utf-8")
    inner = {
        "_v": 2,
        "text": text,
        "reply_to": reply_to,
        "react_to": react_to,
    }
    padded = pad_message(
        json.dumps(inner, separators=(",", ":")).encode("utf-8")
    )
    ct = aes_gcm_encrypt(msg_key, padded, nonce, aad)
    signed_data = (
        from_name.encode("utf-8")
        + counter.to_bytes(8, "big")
        + nonce
        + ct
        + reply_to.to_bytes(8, "big")
        + react_to.to_bytes(8, "big")
    )
    sig = sign_bytes(peer_sk, signed_data)
    return {
        "type": "MESSAGE",
        "from_name": from_name,
        "counter": counter,
        "nonce": base64.b64encode(nonce).decode(),
        "ciphertext": base64.b64encode(ct).decode(),
        "signature": base64.b64encode(sig).decode(),
    }


def _build_v1(peer_sk, from_name, counter, recv_chain, text="hi", reply_to=0, react_to=0):
    chain_at = recv_chain
    for _ in range(counter - 1):
        chain_at = chain_advance(chain_at)
    msg_key = chain_message_key(chain_at)
    nonce = os.urandom(12)
    aad = f"{from_name}:{counter}".encode("utf-8")
    padded = pad_message(text.encode("utf-8"))
    ct = aes_gcm_encrypt(msg_key, padded, nonce, aad)
    signed_data = (
        from_name.encode("utf-8")
        + counter.to_bytes(8, "big")
        + nonce
        + ct
        + reply_to.to_bytes(8, "big")
        + react_to.to_bytes(8, "big")
    )
    sig = sign_bytes(peer_sk, signed_data)
    frame = {
        "type": "MESSAGE",
        "from_name": from_name,
        "counter": counter,
        "nonce": base64.b64encode(nonce).decode(),
        "ciphertext": base64.b64encode(ct).decode(),
        "signature": base64.b64encode(sig).decode(),
    }
    if reply_to:
        frame["reply_to"] = reply_to
    if react_to:
        frame["react_to"] = react_to
    return frame


def test_v2_reply_encrypted_roundtrip(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    app = _App(db)
    frame = _build_v2(peer_sk, "bob", 1, recv_chain, "reply", reply_to=7)
    resp = asyncio.run(app._handle_message(frame))
    assert resp == {"type": "OK"}
    msgs = db.get_messages("bob")
    assert len(msgs) == 1
    assert msgs[0]["content"] == "reply"
    assert msgs[0]["reply_to"] == 7
    assert msgs[0]["react_to"] == 0


def test_v2_react_encrypted_roundtrip(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    app = _App(db)
    frame = _build_v2(peer_sk, "bob", 1, recv_chain, "thumbs", react_to=3)
    resp = asyncio.run(app._handle_message(frame))
    assert resp == {"type": "OK"}
    msgs = db.get_messages("bob")
    assert msgs[0]["react_to"] == 3
    assert msgs[0]["reply_to"] == 0


def test_v2_outer_frame_does_not_expose_reply_react(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    frame = _build_v2(peer_sk, "bob", 1, recv_chain, "x", reply_to=5, react_to=2)
    assert "reply_to" not in frame
    assert "react_to" not in frame


def test_v1_format_still_accepted(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    app = _App(db)
    frame = _build_v1(peer_sk, "bob", 1, recv_chain, "old", reply_to=4)
    assert "reply_to" in frame
    resp = asyncio.run(app._handle_message(frame))
    assert resp == {"type": "OK"}
    msgs = db.get_messages("bob")
    assert msgs[0]["content"] == "old"
    assert msgs[0]["reply_to"] == 4


def test_v2_tampered_inner_ciphertext_fails_decryption(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    app = _App(db)
    frame = _build_v2(peer_sk, "bob", 1, recv_chain, "hello")
    ct = bytearray(base64.b64decode(frame["ciphertext"]))
    ct[5] ^= 0xFF
    frame["ciphertext"] = base64.b64encode(bytes(ct)).decode()
    resp = asyncio.run(app._handle_message(frame))
    assert resp.get("reason") == "dec_fail"
    assert db.get_messages("bob") == []


def test_v1_oversized_reply_to_rejected(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    app = _App(db)
    frame = _build_v1(peer_sk, "bob", 1, recv_chain, "hi", reply_to=0)
    frame["reply_to"] = 2**63
    resp = asyncio.run(app._handle_message(frame))
    assert resp.get("reason") == "bad_frame"


def test_v2_payload_marker_present(db_path):
    db = _setup_db(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    frame = _build_v2(peer_sk, "bob", 1, recv_chain, "hi", reply_to=9)
    ct = base64.b64decode(frame["ciphertext"])
    chain_at = recv_chain
    msg_key = chain_message_key(chain_at)
    aad = b"bob:1"
    from src.crypto import aes_gcm_decrypt
    padded = aes_gcm_decrypt(msg_key, base64.b64decode(frame["nonce"]), ct, aad)
    plaintext = unpad_message(padded).decode("utf-8")
    assert plaintext.startswith("{")
    inner = json.loads(plaintext)
    assert inner["_v"] == 2
    assert inner["reply_to"] == 9