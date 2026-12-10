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


def _setup_peer(db_path, name, port, contact_name, contact_sk):
    db = Database(db_path)
    db.create_identity(
        name=name,
        master=os.urandom(32),
        group_key=os.urandom(32),
        ed_private_hex="00" * 32,
        ed_public_hex="11" * 32,
        totp_secret_hex="22" * 20,
        tcp_port=port,
        x25519_private_hex="33" * 32,
        x25519_public_hex="44" * 32,
    )
    db.upsert_contact(
        contact_name,
        "127.0.0.1",
        port + 10,
        ed_public_to_bytes(contact_sk.public_key()).hex(),
        "bb" * 32,
    )
    db.set_contact_state(contact_name, pending=0)
    return db


class _App:
    def __init__(self, db, name, ed_private=None):
        self.db = db
        self.user_name = name
        self.ed_private = ed_private or generate_ed25519_private()
        self.ed_public = self.ed_private.public_key()
        self.x25519_private = x25519_generate()
        self.x25519_public = self.x25519_private.public_key()
        self.tcp_port = 50510
        self.totp_secret = os.urandom(20)
        self.screen = None
        self.discovery = None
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

    def _get_main_screen(self):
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
_App.start_chat = FluidusApp.start_chat


def _build_chat_start(sender_app, sender_name, eph_pub_raw):
    fields = {
        "type": "CHAT_START",
        "from_name": sender_name,
        "eph_pub": base64.b64encode(eph_pub_raw).decode("ascii"),
        "timestamp": int(time.time() * 1000),
    }
    data = CONTROL_SIG_PREFIX + json.dumps(
        fields, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")
    sig = base64.b64encode(
        sign_bytes(sender_app.ed_private, data)
    ).decode()
    return {**fields, "signature": sig}


def test_simultaneous_initiation_smaller_name_wins(db_path):
    alice_sk = generate_ed25519_private()
    bob_sk = generate_ed25519_private()
    alice_db = _setup_peer(
        db_path + ".a", "alice", 50510, "bob", bob_sk
    )
    bob_db = _setup_peer(
        db_path + ".b", "bob", 50520, "alice", alice_sk
    )

    alice = _App(alice_db, "alice", alice_sk)
    bob = _App(bob_db, "bob", bob_sk)

    alice_eph = x25519_public_to_bytes(
        x25519_generate().public_key()
    )
    bob_eph = x25519_public_to_bytes(
        x25519_generate().public_key()
    )

    alice_db.set_contact_state(
        "bob", session_local_eph_sk_hex="aa" * 32
    )
    bob_db.set_contact_state(
        "alice", session_local_eph_sk_hex="bb" * 32
    )

    async def run():
        alice_chat = _build_chat_start(alice, "alice", alice_eph)
        resp = await bob._handle_chat_start(alice_chat)
        assert resp.get("type") == "CHAT_PENDING"

        bob_contact = bob_db.get_contact("alice")
        assert bob_contact.get("session_local_eph_sk_hex") == ""
        assert bob_contact.get("incoming_request") == 1
        assert (
            bob_contact.get("session_peer_eph_pub_hex")
            == alice_eph.hex()
        )

        bob_chat = _build_chat_start(bob, "bob", bob_eph)
        resp = await alice._handle_chat_start(bob_chat)
        assert resp.get("type") == "CHAT_REJECT"
        assert resp.get("reason") == "already_pending"

        alice_contact = alice_db.get_contact("bob")
        assert (
            alice_contact.get("session_local_eph_sk_hex")
            == "aa" * 32
        )
        assert alice_contact.get("incoming_request") == 0

    try:
        asyncio.run(run())
    finally:
        alice_db.close()
        bob_db.close()
        for suffix in ("", "-wal", "-shm"):
            for ext in (".a", ".b"):
                try:
                    os.unlink(db_path + ext + suffix)
                except Exception:
                    pass


def test_simultaneous_initiation_larger_name_becomes_responder(db_path):
    alice_sk = generate_ed25519_private()
    bob_sk = generate_ed25519_private()
    alice_db = _setup_peer(
        db_path + ".a", "alice", 50510, "bob", bob_sk
    )
    bob_db = _setup_peer(
        db_path + ".b", "bob", 50520, "alice", alice_sk
    )

    alice = _App(alice_db, "alice", alice_sk)
    bob = _App(bob_db, "bob", bob_sk)

    alice_eph = x25519_public_to_bytes(
        x25519_generate().public_key()
    )

    alice_db.set_contact_state(
        "bob", session_local_eph_sk_hex="aa" * 32
    )
    bob_db.set_contact_state(
        "alice", session_local_eph_sk_hex="bb" * 32
    )

    async def run():
        alice_chat = _build_chat_start(alice, "alice", alice_eph)
        resp = await bob._handle_chat_start(alice_chat)
        assert resp.get("type") == "CHAT_PENDING"
        assert resp.get("reason") is None

    try:
        asyncio.run(run())
    finally:
        alice_db.close()
        bob_db.close()
        for suffix in ("", "-wal", "-shm"):
            for ext in (".a", ".b"):
                try:
                    os.unlink(db_path + ext + suffix)
                except Exception:
                    pass