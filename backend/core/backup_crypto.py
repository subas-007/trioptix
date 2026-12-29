"""Backup encryption: a passphrase, a stream of authenticated chunks.

The backup files can be large (every evidence file), so they are encrypted as a stream:

    header  MAGIC (8) | version (1) | log2 scrypt N (1) | r (1) | p (1) | salt (16) | nonce prefix (7)
    chunks  AES-256-GCM over at most CHUNK bytes each, with a 16-byte tag

The key comes from the passphrase by scrypt (salt and cost in the header). Each chunk's nonce is
the prefix, a 4-byte counter and a last-chunk flag. The header is the associated data of every
chunk. So a wrong passphrase, a changed byte, chunks swapped, removed or added, and a file cut
short are each detected: decryption stops with BackupCryptoError before any plaintext of a bad
chunk is written. Only `cryptography` is used (Apache-2.0 / BSD, NOTICE.md).
"""

from __future__ import annotations

import os
import struct
from collections.abc import Iterator
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"TRIOPTIX"
VERSION = 1
CHUNK = 64 * 1024
TAG = 16
#: scrypt cost: N = 2**17, r = 8, p = 1 (128 MiB, about half a second), OWASP's recommendation.
LOG_N, R, P = 17, 8, 1
MIN_PASSPHRASE = 12
_HEADER = struct.Struct(">8sBBBB16s7s")
MAX_CHUNKS = 2**32


class BackupCryptoError(Exception):
    """The file is not an encrypted backup, the passphrase is wrong, or the file was changed."""


def check_passphrase(passphrase: str) -> None:
    if len(passphrase) < MIN_PASSPHRASE:
        raise BackupCryptoError(f"The backup passphrase must be at least {MIN_PASSPHRASE} characters.")


def _key(passphrase: str, salt: bytes, log_n: int, r: int, p: int) -> bytes:
    if not (14 <= log_n <= 22 and 1 <= r <= 32 and 1 <= p <= 16):
        raise BackupCryptoError("This is not a Trioptix encrypted backup (unsupported key settings).")
    return Scrypt(salt=salt, length=32, n=2**log_n, r=r, p=p).derive(passphrase.encode())


def _nonce(prefix: bytes, counter: int, last: bool) -> bytes:
    if counter >= MAX_CHUNKS:
        raise BackupCryptoError("The file is too large to encrypt in one stream.")
    return prefix + struct.pack(">I", counter) + (b"\x01" if last else b"\x00")


def _blocks(source: BinaryIO, size: int) -> Iterator[tuple[bytes, bool]]:
    """Blocks of `size` bytes (the last may be shorter or empty), each with whether it is the last."""
    current = source.read(size)
    while True:
        following = source.read(size)
        if not following:
            yield current, True
            return
        yield current, False
        current = following


def encrypt(source: BinaryIO, target: BinaryIO, passphrase: str) -> None:
    check_passphrase(passphrase)
    salt, prefix = os.urandom(16), os.urandom(7)
    header = _HEADER.pack(MAGIC, VERSION, LOG_N, R, P, salt, prefix)
    aead = AESGCM(_key(passphrase, salt, LOG_N, R, P))
    target.write(header)
    for counter, (block, last) in enumerate(_blocks(source, CHUNK)):
        target.write(aead.encrypt(_nonce(prefix, counter, last), block, header))


def decrypt(source: BinaryIO, target: BinaryIO | None, passphrase: str) -> None:
    """Writes the plaintext to `target`, or only checks the whole file when `target` is None."""
    header = source.read(_HEADER.size)
    if len(header) != _HEADER.size:
        raise BackupCryptoError("This is not a Trioptix encrypted backup (too short).")
    magic, version, log_n, r, p, salt, prefix = _HEADER.unpack(header)
    if magic != MAGIC or version != VERSION:
        raise BackupCryptoError("This is not a Trioptix encrypted backup.")
    aead = AESGCM(_key(passphrase, salt, log_n, r, p))
    counter = 0
    for block, last in _blocks(source, CHUNK + TAG):
        try:
            plain = aead.decrypt(_nonce(prefix, counter, last), block, header)
        except InvalidTag as exc:
            first = "The passphrase is wrong, or the file was changed." if counter == 0 else None
            raise BackupCryptoError(
                first or "The file was changed, cut short or extended: it cannot be decrypted."
            ) from exc
        if target is not None:
            target.write(plain)
        counter += 1
