import time

import pytest

from fluidus_files.config import REPLAY_WINDOW_SECONDS
from fluidus_files.tui import FluidusApp


def test_valid_name_accepts():
    assert FluidusApp._valid_name(None, "alice")
    assert FluidusApp._valid_name(None, "a")
    assert FluidusApp._valid_name(None, "a" * 40)
    assert FluidusApp._valid_name(None, "User Name 123")


def test_valid_name_rejects_empty():
    assert not FluidusApp._valid_name(None, "")


def test_valid_name_rejects_too_long():
    assert not FluidusApp._valid_name(None, "a" * 41)


def test_valid_name_rejects_control_chars():
    assert not FluidusApp._valid_name(None, "a\x00b")
    assert not FluidusApp._valid_name(None, "a\nb")
    assert not FluidusApp._valid_name(None, "a\tb")


def test_valid_name_rejects_non_str():
    assert not FluidusApp._valid_name(None, None)
    assert not FluidusApp._valid_name(None, 123)
    assert not FluidusApp._valid_name(None, b"alice")


def test_valid_hex_accepts():
    assert FluidusApp._valid_hex(None, "00" * 32, 32)
    assert FluidusApp._valid_hex(None, "aa" * 32, 32)
    assert FluidusApp._valid_hex(None, "FF" * 32, 32)


def test_valid_hex_rejects_wrong_length():
    assert not FluidusApp._valid_hex(None, "00" * 31, 32)
    assert not FluidusApp._valid_hex(None, "00" * 33, 32)


def test_valid_hex_rejects_invalid_chars():
    assert not FluidusApp._valid_hex(None, "zz" * 32, 32)
    assert not FluidusApp._valid_hex(None, "  " * 32, 32)


def test_valid_hex_rejects_non_str():
    assert not FluidusApp._valid_hex(None, None, 32)
    assert not FluidusApp._valid_hex(None, b"00" * 32, 32)


def test_valid_code_accepts():
    assert FluidusApp._valid_code(None, "12345678")
    assert FluidusApp._valid_code(None, "00000000")


def test_valid_code_rejects_wrong_length():
    assert not FluidusApp._valid_code(None, "1234567")
    assert not FluidusApp._valid_code(None, "123456789")


def test_valid_code_rejects_non_digit():
    assert not FluidusApp._valid_code(None, "1234567a")
    assert not FluidusApp._valid_code(None, "1234 678")


def test_valid_code_rejects_non_str():
    assert not FluidusApp._valid_code(None, None)
    assert not FluidusApp._valid_code(None, 12345678)


def test_valid_timestamp_now():
    now_ms = int(time.time() * 1000)
    assert FluidusApp._valid_timestamp(None, now_ms)


def test_valid_timestamp_within_window():
    now_ms = int(time.time() * 1000)
    half = REPLAY_WINDOW_SECONDS * 500
    assert FluidusApp._valid_timestamp(None, now_ms - half)
    assert FluidusApp._valid_timestamp(None, now_ms + half)


def test_valid_timestamp_outside_window():
    now_ms = int(time.time() * 1000)
    over = (REPLAY_WINDOW_SECONDS + 10) * 1000
    assert not FluidusApp._valid_timestamp(None, now_ms - over)
    assert not FluidusApp._valid_timestamp(None, now_ms + over)


def test_valid_timestamp_rejects_zero_and_negative():
    assert not FluidusApp._valid_timestamp(None, 0)
    assert not FluidusApp._valid_timestamp(None, -1)


def test_valid_timestamp_rejects_non_int():
    assert not FluidusApp._valid_timestamp(None, None)
    assert not FluidusApp._valid_timestamp(None, "123")
    assert not FluidusApp._valid_timestamp(None, 1.5)