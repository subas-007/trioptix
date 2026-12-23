"""Evidence file acceptance and download headers (Spec §6.6, §8.7; LG-16, LG-17)."""

from __future__ import annotations

import hashlib
import re
import zipfile
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from rest_framework.exceptions import ValidationError

SNIFF_BYTES = 256 * 1024
# What libmagic may report for the allowed kinds (§6.6). XML and YAML are accepted as text.
ALLOWED_MIME = frozenset(
    {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "text/plain",
        "text/csv",
        "application/csv",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.oasis.opendocument.text",
        "application/vnd.oasis.opendocument.spreadsheet",
        "application/zip",
        "application/json",
        "text/xml",
        "application/xml",
        "text/yaml",
        "application/x-yaml",
    }
)
# Never, whatever the extension says (XSS when opened from the origin).
DENIED_MIME = frozenset({"image/svg+xml", "text/html", "application/xhtml+xml"})
INLINE_MIME = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
# Text that a browser could still run as a document.
HTML_MARKERS = re.compile(rb"<\s*(!doctype\s+html|html|script|svg|iframe|body|head|object|embed)\b", re.I)
UNSAFE_FILENAME = re.compile(r"[^\w.\- ]")
# Executable headers, refused whatever libmagic calls the rest (it may say text/plain for a stub).
EXECUTABLE_MAGIC = (
    b"MZ",  # Windows PE / DOS
    b"\x7fELF",  # Linux
    b"\xfe\xed\xfa\xce",  # Mach-O 32
    b"\xfe\xed\xfa\xcf",  # Mach-O 64
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",  # Mach-O universal / Java class
)
EXECUTABLE = "application/x-executable"

TOO_BIG = "The file is larger than {limit} MB."
NOT_ALLOWED = "This kind of file is not accepted ({mime})."
EMPTY_FILE = "The file is empty."


@dataclass(frozen=True)
class CheckedFile:
    content_type: str
    size: int
    sha256: str
    filename: str


ZIP_FAMILY = {
    "application/vnd.oasis.opendocument.text",
    "application/vnd.oasis.opendocument.spreadsheet",
}


def detect_mime(head: bytes, upload: Any = None) -> str:
    """The content's own type, from its bytes (python-magic / libmagic), never the client's header.

    Some libmagic builds call small or plain zip archives "data"; for those the archive itself is
    opened to tell a zip (or an OpenDocument file, by its `mimetype` entry) from anything else.
    """
    import magic  # loaded only where files are checked (native Windows lacks libmagic)

    mime = str(magic.from_buffer(head, mime=True)).lower()
    if mime in {"application/octet-stream", "application/x-zip-compressed"} and head[:4] == b"PK\x03\x04":
        mime = _zip_kind(upload) or mime
    return mime


def _zip_kind(upload: Any) -> str | None:
    if upload is None:
        return None
    upload.seek(0)
    try:
        with zipfile.ZipFile(upload) as archive:
            names = set(archive.namelist())
            if "mimetype" in names:
                declared = archive.read("mimetype").decode("ascii", "replace").strip()
                return declared if declared in ZIP_FAMILY else "application/zip"
            return "application/zip"
    except zipfile.BadZipFile, OSError, KeyError:
        return None
    finally:
        upload.seek(0)


def sanitize_filename(name: str) -> str:
    """LG-17: drop path parts and anything outside `[\\w.\\- ]`; at most 150 characters."""
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = UNSAFE_FILENAME.sub("", base).strip(" .")
    return (cleaned or "attachment")[:150]


def check_upload(upload: Any) -> CheckedFile:
    """LG-16 FILE_OK, or a 400 on `attachment`. Reads the file once to hash it."""
    limit = settings.ATTACHMENT_MAX_SIZE_MB
    size = int(upload.size or 0)
    if size > limit * 1024 * 1024:
        raise ValidationError({"attachment": [TOO_BIG.format(limit=limit)]})
    if size == 0:
        raise ValidationError({"attachment": [EMPTY_FILE]})
    upload.seek(0)
    head = upload.read(SNIFF_BYTES)
    mime = EXECUTABLE if head.startswith(EXECUTABLE_MAGIC) else detect_mime(head, upload)
    if mime in DENIED_MIME or mime not in ALLOWED_MIME:
        raise ValidationError({"attachment": [NOT_ALLOWED.format(mime=mime)]})
    if mime.startswith("text/") and HTML_MARKERS.search(head):
        raise ValidationError({"attachment": [NOT_ALLOWED.format(mime="text/html")]})
    digest = hashlib.sha256()
    upload.seek(0)
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    return CheckedFile(
        content_type=mime, size=size, sha256=digest.hexdigest(), filename=sanitize_filename(upload.name)
    )


def download_headers(filename: str, content_type: str, inline: bool) -> dict[str, str]:
    """LG-17: always nosniff and a sandbox CSP; inline only for raster images when asked."""
    disposition = "inline" if inline and content_type in INLINE_MIME else "attachment"
    return {
        "Content-Disposition": f'{disposition}; filename="{sanitize_filename(filename)}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox",
    }
