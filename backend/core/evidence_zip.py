"""The evidence zip export (R2-6): what the caller sees in the list, nothing else.

Each evidence goes in its own folder, `<ref_id> <name>/`, with its latest revision's file.
`manifest.csv` lists every evidence of the export, with a link-only one or one without revisions
too, so the zip and the list agree row for row.
"""

from __future__ import annotations

import csv
import io
import tempfile
import zipfile
from typing import IO, Any

from django.conf import settings

from core import evidence as evidence_service
from core.api import csv_cell
from core.files import sanitize_filename

MANIFEST = ("ref_id", "name", "status", "expiry_date", "version", "file", "link", "sha256", "size")


def _folder(item: Any) -> str:
    return sanitize_filename(" ".join(filter(None, [item.ref_id, item.name]))) or str(item.pk)


def build_zip(items: list[Any]) -> IO[bytes]:
    limit = settings.EVIDENCE_ZIP_MAX_MB * 1024 * 1024
    latest = {}
    total = 0
    for item in items:
        revisions = sorted(item.revisions.all(), key=lambda r: r.version, reverse=True)
        revision = revisions[0] if revisions else None
        latest[item.pk] = revision
        if revision is not None and revision.attachment:
            total += revision.size or 0
    if total > limit:
        raise evidence_service.ZipTooLarge(
            f"The files add up to more than {settings.EVIDENCE_ZIP_MAX_MB} MB. "
            "Filter the list and export in parts."
        )
    handle = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)
    manifest = io.StringIO()
    writer = csv.writer(manifest)
    writer.writerow(MANIFEST)
    used: set[str] = set()
    with zipfile.ZipFile(handle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in items:
            revision = latest[item.pk]
            folder = _folder(item)
            while folder in used:
                folder += "_"
            used.add(folder)
            path = ""
            if revision is not None and revision.attachment:
                path = f"{folder}/v{revision.version}-{sanitize_filename(revision.filename) or 'file'}"
                with revision.attachment.open("rb") as source, archive.open(path, "w") as target:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        target.write(chunk)
            writer.writerow(
                csv_cell(v)
                for v in [
                    item.ref_id,
                    item.name,
                    evidence_service.effective_status(item.status, item.expiry_date),
                    item.expiry_date.isoformat() if item.expiry_date else "",
                    revision.version if revision else "",
                    path,
                    revision.link if revision else "",
                    revision.hash if revision else "",
                    revision.size if revision and revision.size is not None else "",
                ]
            )
        archive.writestr("manifest.csv", "\ufeff" + manifest.getvalue())
    handle.seek(0)
    return handle
