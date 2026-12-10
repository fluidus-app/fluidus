# Fluidus - Serverless end-to-end encrypted messenger
# Copyright (C) 2026  Viren Sahti
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
from pathlib import Path

APP_NAME = "Fluidus"
APP_VERSION = "1.1.0"
DISCOVERY_PORT = 50505
DISCOVERY_INTERVAL = 2.0
DISCOVERY_TTL = 15.0
TCP_PORT_RANGE = (50510, 50600)
LOGIN_CODE_PERIOD = 60
LOGIN_CODE_DIGITS = 8
PBKDF2_ITERATIONS = 600_000
GROUP_SALT = b"fluidus-group-key-v1"
LOOKUP_SALT = b"fluidus-lookup-v1"
AUDIT_KEY_LABEL = b"fluidus-audit-key-v1"
AUDIT_AAD_PREFIX = b"audit:"
AUDIT_GENESIS_HMAC = "0" * 64
PIN_MIN_LEN = 12
PIN_MAX_LEN = 128
ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST = 64 * 1024
ARGON2_PARALLELISM = 4
PIN_SALT_BYTES = 16
PANIC_SALT_BYTES = 16
PANIC_MARKER_BYTES = 32
PANIC_MARKER = b"\x00" * PANIC_MARKER_BYTES
PANIC_AAD = b"fluidus-panic-v1"
PANIC_PREFIX = "v1:"
VAULT_VERSION = 1
VAULT_KDF_ID = "argon2id-v1"
VAULT_AAD = b"fluidus-vault-v1"
PIN_LOCKOUT_STEPS = ((5, 30), (10, 300), (20, 3600), (50, 86400))
SESSION_INFO = b"fluidus-session-v1"
CHAIN_MSG_LABEL = b"\x02"
CHAIN_NEXT_LABEL = b"\x01"
PAD_BLOCK = 256
SAFETY_NUMBER_DIGITS = 60
REQUEST_TIMEOUT = 6.0
MESSAGE_TIMEOUT = 3.0
STOP_TIMEOUT = 2.0
PROBE_TIMEOUT = 2.0
REPLAY_WINDOW_SECONDS = 60
MAX_MESSAGE_LEN = 8192
MIN_GROUP_CODE_LEN = 12
MAX_GROUP_CODE_LEN = 256
MAX_FRAME_SIZE = 64 * 1024
ADD_RATE_LIMIT_SECONDS = 0.5
MSG_RATE_LIMIT_SECONDS = 0.05
MSG_RATE_LIMIT_BURST = 100
TYPING_RATE_LIMIT_SECONDS = 0.5
ADD_RATE_LIMIT_MAX = 4096
MSG_RATE_LIMIT_MAX = 4096
MAX_SERVER_CONNECTIONS = 64
CONTROL_SIG_PREFIX = b"FLUIDUS-CONTROL-v1:"
UNREAD_MAX = 99
SEARCH_WAIT_SECONDS = 2.0
SESSION_IDLE_TIMEOUT = 1800.0
PRESENCE_INTERVAL = 3.0
ONLINE_WINDOW = 15.0
TYPING_THROTTLE = 1.5
TYPING_DISPLAY_TTL = 3.0
NOTIFY_BODY_MAX = 120
HISTORY_MAX = 20
MAX_CHAIN_GAP = 1000
OUTBOX_RETRY_INTERVAL = 10.0
SEARCH_LIMIT = 50
MESSAGES_PAGE_SIZE = 500
AUTO_LOCK_DEFAULT = 900
AUTO_LOCK_VALUES = [0, 300, 900, 1800, 3600, 14400]
AUTO_LOCK_LABELS = {
    0: "Off",
    300: "5 min",
    900: "15 min",
    1800: "30 min",
    3600: "1 hour",
    14400: "4 hours",
}
BASE_DIR = Path.home() / ".fluidus"
DB_PATH = BASE_DIR / "fluidus.db"


def ensure_dirs():
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        BASE_DIR.chmod(0o700)
    except Exception:
        pass
    if DB_PATH.exists():
        try:
            DB_PATH.chmod(0o600)
        except Exception:
            pass