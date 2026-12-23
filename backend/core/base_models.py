"""Common model conventions (Spec §5)."""

from __future__ import annotations

import uuid

from django.db import models


class AbstractBaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class NameDescriptionMixin(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.name


class CustomFieldsMixin(models.Model):
    """Values of the fields an administrator added to this module's form (release 2, request 2)."""

    custom_fields = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True


class FolderMixin(models.Model):
    """Every model lives in a folder (or declares IAM_SCOPE_FIELD)."""

    folder = models.ForeignKey("iam.Folder", on_delete=models.CASCADE, related_name="+")

    class Meta:
        abstract = True
