"""Encrypt or decrypt a backup file between stdin and stdout (scripts/backup.sh, restore.sh).

    python manage.py backup_crypt encrypt <plain >file.enc
    python manage.py backup_crypt decrypt <file.enc >plain
    python manage.py backup_crypt check <file.enc          (reads it all, writes nothing)

The passphrase comes from the environment variable BACKUP_PASSPHRASE, never from the command line,
so it does not show in the process list.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.backup_crypto import BackupCryptoError, decrypt, encrypt


class Command(BaseCommand):
    help = "Encrypt or decrypt a backup file (stdin to stdout) with BACKUP_PASSPHRASE."
    requires_system_checks: Any = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("action", choices=["encrypt", "decrypt", "check"])

    def handle(self, *args: Any, **options: Any) -> None:
        passphrase = os.environ.get("BACKUP_PASSPHRASE", "")
        if not passphrase:
            raise CommandError("Set BACKUP_PASSPHRASE.")
        source, target = sys.stdin.buffer, sys.stdout.buffer
        try:
            if options["action"] == "encrypt":
                encrypt(source, target, passphrase)
            else:
                decrypt(source, target if options["action"] == "decrypt" else None, passphrase)
        except BackupCryptoError as exc:
            raise CommandError(str(exc)) from exc
        target.flush()
