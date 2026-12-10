import asyncio
import base64
import json
import os
import time

from src.config import CONTROL_SIG_PREFIX
from src.crypto import (
    ed_public_to_bytes,
    generate_ed25519_private,
    sign_bytes,
    x25519_generate,
    x25519_public_to_bytes,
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

    async def _send_presence_now(self, name):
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
_App._handle_chat_start = FluidusApp._handle_chat_start
_App._handle_chat_accept = FluidusApp._handle_chat_accept
_App._handle_clear_accept = FluidusApp._handle_clear_accept


def _register(db, peer_sk, **state):
    db.upsert_contact(
        "bob", "10.0.0.5", 50520,
        ed_public_to_bytes(peer_sk.public_key()).hex(),
        "bb" * 32,
    )
    if state:
        db.set_contact_state("bob", **state)


def _signed(peer_sk, fields):
    data = CONTROL_SIG_PREFIX + json.dumps(
        fields, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    sig = base64.b64encode(sign_bytes(peer_sk, data)).decode()
    return {**fields, "signature": sig}


def _chat_start(peer_sk, name="bob"):
    return _signed(
        peer_sk,
        {
            "type": "CHAT_START",
            "from_name": name,
            "eph_pub": base64.b64encode(os.urandom(32)).decode(),
            "timestamp": int(time.time() * 1000),
        },
    )


def _chat_accept(peer_sk, name="bob"):
    return _signed(
        peer_sk,
        {
            "type": "CHAT_ACCEPT",
            "from_name": name,
            "eph_pub": base64.b64encode(os.urandom(32)).decode(),
            "timestamp": int(time.time() * 1000),
        },
    )


def _clear_accept(peer_sk, name="bob"):
    return _signed(
        peer_sk,
        {
            "type": "CLEAR_ACCEPT",
            "from_name": name,
            "timestamp": int(time.time() * 1000),
        },
    )


def test_chat_start_when_already_active_returns_reject(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(
        db,
        peer_sk,
        chat_started=1,
        session_established=1,
        pending=0,
    )
    app = _App(db)
    frame = _chat_start(peer_sk)
    resp = asyncio.run(app._handle_chat_start(frame))
    assert resp.get("type") == "CHAT_REJECT"
    assert resp.get("reason") == "already_active"


def test_chat_start_pending_does_not_clear_peer_eph(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(db, peer_sk, chat_started=1, session_established=1, pending=0)
    contact = db.get_contact("bob")
    original_eph = contact.get("session_peer_eph_pub_hex", "")
    app = _App(db)
    asyncio.run(app._handle_chat_start(_chat_start(peer_sk)))
    contact = db.get_contact("bob")
    assert contact.get("session_peer_eph_pub_hex", "") == original_eph


def test_chat_accept_when_already_established_is_noop(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(
        db,
        peer_sk,
        chat_started=1,
        session_established=1,
        pending=0,
        send_chain_key_hex="aa" * 32,
        recv_chain_key_hex="bb" * 32,
        send_counter=5,
        recv_counter=5,
    )
    app = _App(db)
    resp = asyncio.run(app._handle_chat_accept(_chat_accept(peer_sk)))
    assert resp == {"type": "OK"}
    contact = db.get_contact("bob")
    assert contact["send_chain_key_hex"] == "aa" * 32
    assert contact["recv_chain_key_hex"] == "bb" * 32
    assert contact["send_counter"] == 5
    assert contact["recv_counter"] == 5


def test_clear_accept_without_pending_does_not_clear(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(db, peer_sk, chat_started=1, session_established=1, pending=0)
    db.add_message("bob", "in", "important")
    assert len(db.get_messages("bob")) == 1
    app = _App(db)
    resp = asyncio.run(
        app._handle_clear_accept(_clear_accept(peer_sk))
    )
    assert resp == {"type": "OK"}
    msgs = db.get_messages("bob")
    assert len(msgs) == 1
    assert msgs[0]["content"] == "important"


def test_clear_accept_with_pending_clears(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(
        db,
        peer_sk,
        chat_started=1,
        session_established=1,
        pending=0,
        clear_pending=1,
    )
    db.add_message("bob", "in", "old")
    app = _App(db)
    resp = asyncio.run(
        app._handle_clear_accept(_clear_accept(peer_sk))
    )
    assert resp == {"type": "OK"}
    assert db.get_messages("bob") == []
    assert db.get_contact("bob")["clear_pending"] == 0