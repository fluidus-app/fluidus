import asyncio
import base64
import os
import time

from src.crypto import (
    ed_public_to_bytes,
    generate_ed25519_private,
    sign_bytes,
)
from src.config import CONTROL_SIG_PREFIX
import json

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
_App._handle_typing = FluidusApp._handle_typing


def _register(db, peer_sk):
    db.upsert_contact(
        "bob", "10.0.0.5", 50520,
        ed_public_to_bytes(peer_sk.public_key()).hex(),
        "bb" * 32,
    )
    db.set_contact_state(
        "bob",
        chat_started=1,
        session_established=1,
        pending=0,
        send_chain_key_hex="00" * 32,
        recv_chain_key_hex="11" * 32,
        send_counter=0,
        recv_counter=0,
    )


def _typing_frame(peer_sk, name="bob"):
    fields = {
        "type": "TYPING",
        "from_name": name,
        "timestamp": int(time.time() * 1000),
    }
    data = CONTROL_SIG_PREFIX + json.dumps(
        fields, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    sig = base64.b64encode(sign_bytes(peer_sk, data)).decode()
    return {**fields, "signature": sig}


def test_typing_rate_limit_blocks_second(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(db, peer_sk)
    app = _App(db)

    async def run():
        frame = _typing_frame(peer_sk)
        await app._handle_typing(frame)
        first_ts = app._last_typing_seen["bob"]
        await app._handle_typing(frame)
        second_ts = app._last_typing_seen["bob"]
        return first_ts, second_ts

    first_ts, second_ts = asyncio.run(run())
    assert first_ts == second_ts


def test_typing_rate_limit_allows_after_window(db_path):
    db = _setup(db_path)
    peer_sk = generate_ed25519_private()
    _register(db, peer_sk)
    app = _App(db)

    async def run():
        frame = _typing_frame(peer_sk)
        await app._handle_typing(frame)
        first_ts = app._last_typing_seen["bob"]
        app._last_typing_seen["bob"] = time.time() - 1.0
        app._peer_typing["bob"] = 0
        await app._handle_typing(frame)
        second_ts = app._last_typing_seen["bob"]
        return first_ts, second_ts

    first_ts, second_ts = asyncio.run(run())
    assert second_ts > first_ts


def test_prune_keeps_recent_entries():
    app = _App(None)
    now = time.time()
    d = {}
    for i in range(5):
        d[f"fresh_{i}"] = now
    for i in range(5):
        d[f"stale_{i}"] = now - 120
    app._prune_dict(d, 5)
    assert len(d) == 5
    for i in range(5):
        assert f"fresh_{i}" in d
    for i in range(5):
        assert f"stale_{i}" not in d


def test_prune_trims_oldest_half_when_still_over_cap():
    app = _App(None)
    d = {}
    for i in range(10):
        d[f"k{i}"] = time.time() + i
    app._prune_dict(d, 5)
    assert len(d) == 5
    for i in range(5, 10):
        assert f"k{i}" in d


def test_prune_noop_below_cap():
    app = _App(None)
    d = {"a": time.time(), "b": time.time()}
    app._prune_dict(d, 10)
    assert len(d) == 2