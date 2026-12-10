import asyncio
import base64
import os
import time
from unittest.mock import patch

import src.tui.app_handlers as handlers_mod
from src.crypto import (
    aes_gcm_encrypt,
    chain_advance,
    chain_message_key,
    ed_public_to_bytes,
    generate_ed25519_private,
    pad_message,
    sign_bytes,
)
from src.database import Database
from src.tui import FluidusApp


def _setup(db_path):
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
        self.x25519_private = None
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


def _build_v2(peer_sk, from_name, counter, recv_chain, text="hi"):
    chain_at = recv_chain
    for _ in range(counter - 1):
        chain_at = chain_advance(chain_at)
    msg_key = chain_message_key(chain_at)
    nonce = os.urandom(12)
    aad = f"{from_name}:{counter}".encode("utf-8")
    inner = (
        '{"_v":2,"text":"' + text + '","reply_to":0,"react_to":0}'
    ).encode("utf-8")
    padded = pad_message(inner)
    ct = aes_gcm_encrypt(msg_key, padded, nonce, aad)
    signed_data = (
        from_name.encode("utf-8")
        + counter.to_bytes(8, "big")
        + nonce + ct
        + (0).to_bytes(8, "big")
        + (0).to_bytes(8, "big")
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


def test_two_simultaneous_messages_same_counter(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    recv_chain = os.urandom(32)
    _register_bob(db, peer_sk, recv_chain)
    app = _App(db)

    frame_a = _build_v2(peer_sk, "bob", 1, recv_chain, "first")
    frame_b = _build_v2(peer_sk, "bob", 1, recv_chain, "second")

    async def run():
        with patch.object(handlers_mod, "MSG_RATE_LIMIT_SECONDS", 0):
            results = await asyncio.gather(
                app._handle_message(frame_a),
                app._handle_message(frame_b),
            )
        return results

    results = asyncio.run(run())
    oks = [r for r in results if r.get("type") == "OK"]
    replays = [r for r in results if r.get("reason") == "replay"]
    assert len(oks) == 1
    assert len(replays) == 1
    msgs = db.get_messages("bob")
    assert len(msgs) == 1


def test_two_contacts_do_not_block_each_other(db_path):
    db = _setup(db_path)
    peer_bob = generate_ed25519_private()
    peer_carol = generate_ed25519_private()
    recv_bob = os.urandom(32)
    recv_carol = os.urandom(32)
    _register_bob(db, peer_bob, recv_bob)
    db.upsert_contact(
        "carol", "10.0.0.6", 50521,
        ed_public_to_bytes(peer_carol.public_key()).hex(),
        "dd" * 32,
    )
    db.set_contact_state(
        "carol",
        chat_started=1,
        session_established=1,
        pending=0,
        send_chain_key_hex="00" * 32,
        recv_chain_key_hex=recv_carol.hex(),
        send_counter=0,
        recv_counter=0,
    )
    app = _App(db)

    frame_bob = _build_v2(peer_bob, "bob", 1, recv_bob, "from bob")
    frame_carol = _build_v2(peer_carol, "carol", 1, recv_carol, "from carol")

    async def run():
        with patch.object(handlers_mod, "MSG_RATE_LIMIT_SECONDS", 0):
            results = await asyncio.gather(
                app._handle_message(frame_bob),
                app._handle_message(frame_carol),
            )
        return results

    results = asyncio.run(run())
    assert all(r == {"type": "OK"} for r in results)
    assert len(db.get_messages("bob")) == 1
    assert len(db.get_messages("carol")) == 1