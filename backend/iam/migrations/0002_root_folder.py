"""FR-IAM-01: exactly one root folder, created by migration. Also the DB cache table (ADR-0003)."""

import uuid

from django.core.management import call_command
from django.db import migrations


def create_root(apps, schema_editor):
    Folder = apps.get_model("iam", "Folder")
    FolderAncestor = apps.get_model("iam", "FolderAncestor")
    if Folder.objects.filter(content_type="GL").exists():
        return
    root = Folder.objects.create(id=uuid.uuid4(), name="Global", content_type="GL", builtin=True)
    FolderAncestor.objects.create(ancestor=root, descendant=root, depth=0)


def create_cache_table(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):
    dependencies = [("iam", "0001_initial")]

    operations = [
        migrations.RunPython(create_root, migrations.RunPython.noop),
        migrations.RunPython(create_cache_table, migrations.RunPython.noop),
    ]
