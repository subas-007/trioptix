"""Singleton settings (Spec §6.8). Both live in the root folder."""

from __future__ import annotations

from typing import Any, ClassVar

from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin

DEFAULT_GLOBAL_SETTINGS: dict[str, Any] = {
    "currency": "€",
    "security_objective_scale": "1-4",
    "default_language": "en",
}
# R1 modules that can be switched off. Disabled modules are hidden in the UI and rejected by the API.
DEFAULT_FEATURE_FLAGS: dict[str, bool] = {
    "compliance": True,
    "risk": True,
    "assets": True,
    "vulnerabilities": True,
    "evidence": True,
    # Release 2
    "patches": True,
    "threat_intel": True,
    "third_party": True,
    # R2-3
    "incidents": True,
}


class _Singleton(AbstractBaseModel, FolderMixin):
    value = models.JSONField(default=dict)
    DEFAULTS: ClassVar[dict[str, Any]] = {}

    class Meta:
        abstract = True

    @classmethod
    def load(cls) -> Any:
        from iam.models import Folder

        obj = cls.objects.first()  # type: ignore[attr-defined]
        if obj is None:
            obj = cls.objects.create(folder=Folder.get_root_folder(), value=dict(cls.DEFAULTS))  # type: ignore[attr-defined]
        return obj

    def merged(self) -> dict[str, Any]:
        return {**self.DEFAULTS, **{k: v for k, v in self.value.items() if k in self.DEFAULTS}}

    def __str__(self) -> str:
        return type(self).__name__


class GlobalSettings(_Singleton):
    DEFAULTS: ClassVar[dict[str, Any]] = DEFAULT_GLOBAL_SETTINGS

    class Meta:
        verbose_name_plural = "global settings"


class FeatureFlags(_Singleton):
    DEFAULTS: ClassVar[dict[str, Any]] = DEFAULT_FEATURE_FLAGS

    class Meta:
        verbose_name_plural = "feature flags"
