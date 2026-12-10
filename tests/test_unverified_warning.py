import asyncio
import os
from unittest.mock import AsyncMock, patch

from src.crypto import generate_ed25519_private, x25519_generate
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
        self._unverified_warned = set()
        self.notifications = []

    def notify(self, msg, **kw):
        self.notifications.append((msg, kw))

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
    db.set_contact_state(
        "bob",
        chat_started=1,
        session_established=1,
        pending=0,
        verified=0,
        send_chain_key_hex="00" * 32,
        recv_chain_key_hex="11" * 32,
        send_counter=0,
        recv_counter=0,
    )
    return db


def test_unverified_warning_fires_once(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = {"type": "OK"}
        for _ in range(3):
            asyncio.run(
                FluidusApp.send_chat_message(app, "bob", "hi")
            )
    warnings = [
        n for n, kw in app.notifications
        if "NOT verified" in n
    ]
    assert len(warnings) == 1


def test_unverified_warning_not_after_verified(db_path):
    db = _setup(db_path)
    db.set_contact_state("bob", verified=1)
    app = _FakeApp(db)
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = {"type": "OK"}
        asyncio.run(
            FluidusApp.send_chat_message(app, "bob", "hi")
        )
    warnings = [
        n for n, kw in app.notifications
        if "NOT verified" in n
    ]
    assert len(warnings) == 0


def test_outbox_send_does_not_warn(db_path):
    db = _setup(db_path)
    app = _FakeApp(db)
    with patch("src.tui.send_request", new_callable=AsyncMock) as mock:
        mock.return_value = {"type": "OK"}
        asyncio.run(
            FluidusApp.send_chat_message(
                app, "bob", "hi", from_outbox=True
            )
        )
    warnings = [
        n for n, kw in app.notifications
        if "NOT verified" in n
    ]
    assert len(warnings) == 0