"""Form definitions an administrator customises per module (release 2, request 2)."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin


class FormSchema(AbstractBaseModel, FolderMixin):
    """One per module. `definition` = {"fields": [...]} (see customization.engine.DEFINITION_SCHEMA).

    Built-in fields appear only to override their label, help, placeholder, order, Required or to
    hide an optional one; custom fields carry their full definition. Custom values live in each
    record's `custom_fields` JSON. Fields are archived, never removed, so old records keep their data.
    """

    module = models.CharField(max_length=50, unique=True)
    definition = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        ordering: ClassVar = ["module"]

    def __str__(self) -> str:
        return f"Form: {self.module}"

    @property
    def fields(self) -> list[dict[str, Any]]:
        value = (self.definition or {}).get("fields", [])
        return value if isinstance(value, list) else []
