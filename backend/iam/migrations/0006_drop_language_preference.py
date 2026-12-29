"""English only (owner's decision, 2026-12-24): the saved interface language goes."""

from __future__ import annotations

from typing import Any

from django.db import migrations


def drop_lang(apps: Any, schema_editor: Any) -> None:
    User = apps.get_model("iam", "User")
    for user in User.objects.filter(preferences__has_key="lang").only("pk", "preferences"):
        user.preferences.pop("lang", None)
        user.save(update_fields=["preferences"])


class Migration(migrations.Migration):
    dependencies = [("iam", "0005_r31_sign_in")]

    operations = [migrations.RunPython(drop_lang, migrations.RunPython.noop)]
