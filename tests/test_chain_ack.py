import asyncio
import os
from unittest.mock import AsyncMock, patch

import pytest

from src.crypto import (
    ed_private_to_bytes,
    generate_ed25519_private,
    x25519_generate,
)
from src.database import Database
from src.tui import FluidusApp


class _FakeApp:
    def __init__(self, db):
        self.db = db
        self.user_name = "alice"
        self.ed_private = generate_ed25519_private()
        self.x25519_private = x25519_generate()
        self.x25519_public = self.x25519_private.public_key()
        self._outbox = {}
        self._contact_locks = {}
        self._last_activity = {}
        self._last_heard = {}
        self._peer_offline = {}
        self._msg_attempts = {}
        self._msg_attempts_by_name = {}
        self._unverified_warned = set()
        self.notifications = []

    def notify(self, msg, **kw):
        self.notifications.append(msg)

    def _resolve_peer_address(self, contact):
        return ("127.0.0.1", 50510)

    def _get_contact_lock(self, name):
        if name not in self._contact_locks:
            self._contact_locks[name] = asyncio.Lock()
        return self._contact_locks[name]

    def _touch_activity(self, name):
        pass

    def _touch_heard(self, name):
        pass

    def _refresh_visible_messages(self):
        pass

    def _mark_offline(self, name):
        pass

    def _refresh_main(self):
        pass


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
    db.upsert_contact("bob", "10.0.0.5", 50520, "aa" * 32, "bb" * 32)
    chain = "00" * 32
    db.set_contact_state(
        "bob",
        chat_started=1,
        session_established=1,
        send_chain_key_hex=chain,
        recv_chain_key_hex="11" * 32,
        send_counter=0,
        recv_counter=0,
    )
    return db


def test_send_failure_does_not_advance_chain(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    original_chain = "00" * 32
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = None
        ok = asyncio.run(
            FluidusApp.send_chat_message(app, "bob", "hi")
        )
    assert ok is True
    contact = db.get_contact("bob")
    assert contact["send_chain_key_hex"] == original_chain
    assert contact["send_counter"] == 0
    assert db.get_messages("bob") == []
    assert "bob" in app._outbox


def test_success_advances_chain_once(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = {"type": "OK"}
        ok = asyncio.run(
            FluidusApp.send_chat_message(app, "bob", "hi")
        )
    assert ok is True
    contact = db.get_contact("bob")
    assert contact["send_counter"] == 1
    assert contact["send_chain_key_hex"] != "00" * 32


def test_replay_response_treated_as_success(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = {"type": "ERROR", "reason": "replay"}
        ok = asyncio.run(
            FluidusApp.send_chat_message(app, "bob", "hi")
        )
    assert ok is True
    contact = db.get_contact("bob")
    assert contact["send_counter"] == 1
    msgs = db.get_messages("bob")
    assert len(msgs) == 1
    assert msgs[0]["content"] == "hi"


def test_other_error_does_not_advance_chain(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = {"type": "ERROR", "reason": "dec_fail"}
        ok = asyncio.run(
            FluidusApp.send_chat_message(app, "bob", "hi")
        )
    assert ok is False
    contact = db.get_contact("bob")
    assert contact["send_counter"] == 0
    assert contact["send_chain_key_hex"] == "00" * 32


def test_outbox_retry_does_not_double_advance(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    app._outbox["bob"] = [
        {"text": "retry", "reply_to": 0, "react_to": 0}
    ]
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = None
        asyncio.run(
            FluidusApp.send_chat_message(
                app, "bob", "retry", from_outbox=True
            )
        )
        assert db.get_contact("bob")["send_counter"] == 0
        mock.return_value = {"type": "OK"}
        ok = asyncio.run(
            FluidusApp.send_chat_message(
                app, "bob", "retry", from_outbox=True
            )
        )
    assert ok is True
    assert db.get_contact("bob")["send_counter"] == 1