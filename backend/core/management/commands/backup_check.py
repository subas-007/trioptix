"""P2-1: refuse a backup this code cannot run — one whose database has migrations it doesn't know.

Reads the manifest (`backup_info`) on standard input or from a path. Needs no database. A backup
from older code is fine: the stack migrates it forward when it starts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db.migrations.loader import MigrationLoader

from core.management.commands.backup_info import FORMAT


def unknown(manifest: dict[str, Any]) -> list[str]:
    """`app.migration` names the backup has applied and this code does not ship."""
    known = set(MigrationLoader(None, ignore_no_migrations=True).disk_migrations)
    return sorted(
        f"{app}.{name}"
        for app, names in (manifest.get("migrations") or {}).items()
        for name in names
        if (app, name) not in known
    )


class Command(BaseCommand):
    help = "Check that a backup manifest can be restored with this code."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("manifest", nargs="?", default="-", help="Path, or - for standard input.")

    def handle(self, *args: Any, **options: Any) -> None:
        path = options["manifest"]
        try:
            text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
            manifest = json.loads(text)
        except (OSError, ValueError) as exc:
            raise CommandError(f"The manifest could not be read: {exc}") from exc
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise CommandError("This is not a Trioptix backup manifest, or its format is not known.")
        newer = unknown(manifest)
        if newer:
            raise CommandError(
                "This backup comes from a newer version of Trioptix: its database has migrations this "
                f"code doesn't have ({', '.join(newer[:5])}{', ...' if len(newer) > 5 else ''}). "
                "Restore it with the version that made it, or a newer one."
            )
        self.stdout.write(
            f"OK: backup of {manifest.get('created_at', '?')} from version {manifest.get('version', '?')}."
        )
