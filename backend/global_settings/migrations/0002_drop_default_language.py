"""English only (owner's decision, 2026-12-24): the default interface language setting goes."""

from __future__ import annotations

from typing import Any

from django.db import migrations


def drop_default_language(apps: Any, schema_editor: Any) -> None:
    GlobalSettings = apps.get_model("global_settings", "GlobalSettings")
    for row in GlobalSettings.objects.filter(value__has_key="default_language"):
        row.value.pop("default_language", None)
        row.save(update_fields=["value"])


class Migration(migrations.Migration):
    dependencies = [("global_settings", "0001_initial")]

    operations = [migrations.RunPython(drop_default_language, migrations.RunPython.noop)]
