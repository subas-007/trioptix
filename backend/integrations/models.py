"""A connection to an external API that feeds one module (release 2, request 4)."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin


class Connection(AbstractBaseModel, FolderMixin):
    """Lives in the root folder: administrators only. Imports go into `target_folder`."""

    class Method(models.TextChoices):
        GET = "GET", "GET"
        POST = "POST", "POST"

    class Auth(models.TextChoices):
        NONE = "none", "No authentication"
        BEARER = "bearer", "Bearer token"
        API_KEY = "api_key", "API key header"
        BASIC = "basic", "Basic auth"
        OAUTH2 = "oauth2", "OAuth 2.0 (client credentials)"

    name = models.CharField(max_length=200, unique=True)
    module = models.CharField(max_length=50)
    target_folder = models.ForeignKey("iam.Folder", on_delete=models.PROTECT, related_name="+")
    enabled = models.BooleanField(default=True)
    base_url = models.URLField(max_length=2048)
    method = models.CharField(max_length=6, choices=Method.choices, default=Method.GET)
    auth_type = models.CharField(max_length=10, choices=Auth.choices, default=Auth.NONE)
    # Not secret: {"header_name", "username", "token_url", "client_id", "scope"}.
    auth_config = models.JSONField(default=dict, blank=True)
    # [{"name": "Accept", "value": "application/json"}]; secret header values live in secret_blob.
    headers = models.JSONField(default=list, blank=True)
    body = models.TextField(blank=True, default="")
    polling_minutes = models.PositiveIntegerField(default=0)
    verify_tls = models.BooleanField(default=True)
    # Where the list of records sits in the response, dotted: "data.items". Empty: the response.
    records_path = models.CharField(max_length=200, blank=True, default="")
    # [{"source": "cve.score", "target": "cvss_score", "transform": "number", "default": ""}]
    mapping = models.JSONField(default=list, blank=True)
    # The target field that identifies a record already imported (updated, not duplicated).
    match_on = models.CharField(max_length=100, default="name")
    # Fernet token of {"token", "api_key", "password", "client_secret", "header:<name>": value}.
    secret_blob = models.TextField(blank=True, default="")
    last_test = models.JSONField(null=True, blank=True)
    last_import = models.JSONField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def secrets(self) -> dict[str, Any]:
        from integrations.crypto import unseal

        return unseal(self.secret_blob)
