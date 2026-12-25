"""R3-7: the assistant's settings, one row in the root domain. The API key is sealed at rest."""

from __future__ import annotations

from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin

#: The models an administrator may choose. The first is the default.
MODELS: tuple[str, ...] = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")
EFFORTS: tuple[str, ...] = ("low", "medium", "high")


class AssistantSettings(AbstractBaseModel, FolderMixin):
    enabled = models.BooleanField(default=False)
    model = models.CharField(max_length=64, default=MODELS[0])
    effort = models.CharField(max_length=16, default="medium")
    sealed_key = models.TextField(blank=True, default="")

    class Meta:
        verbose_name_plural = "assistant settings"

    def __str__(self) -> str:
        return "Assistant settings"

    @classmethod
    def load(cls) -> AssistantSettings:
        from iam.models import Folder

        obj = cls.objects.first()
        return obj if obj is not None else cls.objects.create(folder=Folder.get_root_folder())

    @property
    def api_key(self) -> str:
        from integrations.crypto import unseal

        return str(unseal(self.sealed_key).get("api_key") or "")

    @api_key.setter
    def api_key(self, value: str) -> None:
        from integrations.crypto import seal

        self.sealed_key = seal({"api_key": value}) if value else ""

    @property
    def available(self) -> bool:
        return self.enabled and bool(self.api_key)
