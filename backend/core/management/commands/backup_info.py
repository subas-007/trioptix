"""P2-1: the backup manifest — what made the backup, and every migration the database has.

`scripts/backup.sh` writes it next to the dump. `backup_check` reads it back before a restore.
"""

from __future__ import annotations

import json
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.utils import timezone

FORMAT = 1


def applied() -> dict[str, list[str]]:
    """Every applied migration, by app, in name order."""
    out: dict[str, list[str]] = {}
    for app, name in sorted(MigrationRecorder(connection).applied_migrations()):
        out.setdefault(app, []).append(name)
    return out


class Command(BaseCommand):
    help = "Print the backup manifest (JSON) for this database."

    def handle(self, *args: Any, **options: Any) -> None:
        manifest = {
            "format": FORMAT,
            "product": settings.PRODUCT_NAME,
            "version": settings.VERSION,
            "commit": settings.BUILD_COMMIT,
            "created_at": timezone.now().isoformat(timespec="seconds"),
            "migrations": applied(),
        }
        self.stdout.write(json.dumps(manifest, indent=2))
