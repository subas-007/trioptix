"""P2-1: the backup manifest, and the check that refuses a backup from a newer version.

The round trip itself (dump, wipe, restore, compare) is `scripts/test_backup.sh`, run in CI.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

pytestmark = pytest.mark.django_db


def _manifest() -> dict:
    out = io.StringIO()
    call_command("backup_info", stdout=out)
    return json.loads(out.getvalue())


def _check(manifest: dict, tmp_path: Path) -> str:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    out = io.StringIO()
    call_command("backup_check", str(path), stdout=out)
    return out.getvalue()


def test_the_manifest_names_every_applied_migration():
    manifest = _manifest()
    assert manifest["format"] == 1 and manifest["product"] == "Trioptix"
    assert "0001_initial" in manifest["migrations"]["iam"]
    assert manifest["migrations"]["core"] == sorted(manifest["migrations"]["core"])


def test_this_code_restores_its_own_backup_and_an_older_one(tmp_path):
    manifest = _manifest()
    assert _check(manifest, tmp_path).startswith("OK")
    manifest["migrations"]["core"] = manifest["migrations"]["core"][:3]  # an older database
    assert _check(manifest, tmp_path).startswith("OK")


def test_a_backup_from_a_newer_version_is_refused(tmp_path):
    manifest = _manifest()
    manifest["migrations"]["core"].append("9999_from_the_future")
    manifest["migrations"]["newapp"] = ["0001_initial"]
    with pytest.raises(CommandError) as exc:
        _check(manifest, tmp_path)
    assert "newer version" in str(exc.value)
    assert "core.9999_from_the_future" in str(exc.value) and "newapp.0001_initial" in str(exc.value)


@pytest.mark.parametrize("text", ["not json", "[]", '{"format": 2}'])
def test_a_foreign_file_is_refused(tmp_path, text):
    path = tmp_path / "manifest.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("backup_check", str(path))
