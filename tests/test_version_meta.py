import os

from src.config import APP_VERSION
from src.database import Database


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
    return db


def test_identity_contains_version(db_path):
    db = _setup(db_path)
    identity = db.get_identity()
    assert identity["version"] == APP_VERSION


def test_version_not_plaintext_in_raw_row(db_path):
    db = _setup(db_path)
    row = db.conn.execute(
        "SELECT data_enc FROM identity WHERE id = 1"
    ).fetchone()
    raw = row["data_enc"]
    assert '"version"' not in raw
    assert APP_VERSION not in raw


def test_version_updated_on_key_rotation(db_path):
    db = _setup(db_path)
    db.update_identity_keys(
        ed_private_hex="aa" * 32,
        ed_public_hex="bb" * 32,
        x25519_private_hex="cc" * 32,
        x25519_public_hex="dd" * 32,
    )
    identity = db.get_identity()
    assert identity["version"] == APP_VERSION
    assert identity["ed_private_hex"] == "aa" * 32


def test_version_persists_across_reopen(db_path):
    db = _setup(db_path)
    master = db.key
    db.close()
    db2 = Database(db_path)
    assert db2.set_master(master)
    identity = db2.get_identity()
    assert identity["version"] == APP_VERSION