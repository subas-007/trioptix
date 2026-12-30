"""Backup encryption (core/backup_crypto.py): what goes in comes out, and every change is caught."""

from __future__ import annotations

import io
import os

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core import backup_crypto
from core.backup_crypto import CHUNK, TAG, BackupCryptoError, decrypt, encrypt

PASS = "correct horse battery"
HEADER = 35
DEFAULT_LOG_N = backup_crypto.LOG_N  # read before the fixture lowers it


@pytest.fixture(autouse=True)
def cheap_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real cost (N = 2**17) is checked once below; the rest use the cheapest allowed."""
    monkeypatch.setattr(backup_crypto, "LOG_N", 14)


def sealed(data: bytes, passphrase: str = PASS) -> bytes:
    out = io.BytesIO()
    encrypt(io.BytesIO(data), out, passphrase)
    return out.getvalue()


def opened(blob: bytes, passphrase: str = PASS) -> bytes:
    out = io.BytesIO()
    decrypt(io.BytesIO(blob), out, passphrase)
    return out.getvalue()


@pytest.mark.parametrize("size", [0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 3 * CHUNK, 3 * CHUNK + 17])
def test_round_trip_at_every_chunk_boundary(size: int) -> None:
    data = os.urandom(size)
    blob = sealed(data)
    assert data not in blob or size == 0
    assert len(blob) == HEADER + size + TAG * max(1, -(-size // CHUNK))
    assert opened(blob) == data


def test_each_backup_has_its_own_salt_and_nonces() -> None:
    assert sealed(b"same") != sealed(b"same")


def test_the_default_cost_is_owasps() -> None:
    assert (backup_crypto.R, backup_crypto.P) == (8, 1)
    assert DEFAULT_LOG_N == 17
    blob = bytearray(sealed(b"x"))
    assert blob[9] == 14  # the cost used is written in the header, and read back from it


def test_a_wrong_passphrase_is_refused() -> None:
    with pytest.raises(BackupCryptoError, match="passphrase is wrong"):
        opened(sealed(b"secret"), "another passphrase")


def test_a_short_passphrase_is_refused() -> None:
    with pytest.raises(BackupCryptoError, match="at least 12"):
        sealed(b"x", "short")


def test_a_changed_byte_is_caught_anywhere() -> None:
    blob = sealed(os.urandom(2 * CHUNK + 5))
    for position in (3, 12, HEADER + 1, HEADER + CHUNK + TAG + 2, len(blob) - 1):
        changed = bytearray(blob)
        changed[position] ^= 1
        with pytest.raises(BackupCryptoError):
            opened(bytes(changed))


def test_a_file_cut_short_at_a_chunk_boundary_is_caught() -> None:
    blob = sealed(os.urandom(3 * CHUNK))
    with pytest.raises(BackupCryptoError, match="cut short"):
        opened(blob[: HEADER + 2 * (CHUNK + TAG)])
    with pytest.raises(BackupCryptoError):
        opened(blob[:HEADER])


def test_swapped_or_extended_chunks_are_caught() -> None:
    blob = sealed(os.urandom(2 * CHUNK + 9))
    head, one, two = blob[:HEADER], blob[HEADER : HEADER + CHUNK + TAG], blob[HEADER + CHUNK + TAG :]
    with pytest.raises(BackupCryptoError):
        opened(head + two + one)
    with pytest.raises(BackupCryptoError):
        opened(blob + one)


def test_a_plain_file_is_not_taken_for_a_backup() -> None:
    with pytest.raises(BackupCryptoError, match="not a Trioptix encrypted backup"):
        opened(b"PGDMP" + os.urandom(100))


def test_check_reads_everything_and_writes_nothing() -> None:
    decrypt(io.BytesIO(sealed(os.urandom(CHUNK + 3))), None, PASS)


def test_the_command_needs_the_passphrase(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BACKUP_PASSPHRASE", raising=False)
    with pytest.raises(CommandError, match="Set BACKUP_PASSPHRASE"):
        call_command("backup_crypt", "encrypt")
