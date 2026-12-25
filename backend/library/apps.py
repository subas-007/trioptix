from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _register_bundled(**_kwargs: Any) -> None:
    from iam.models import Folder
    from library.services import register_bundled

    if Folder.objects.filter(content_type=Folder.ContentType.ROOT).exists():
        register_bundled()


class LibraryConfig(AppConfig):
    name = "library"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from library.models import (
            Framework,
            LibraryDraft,
            LoadedLibrary,
            ReferenceControl,
            RiskMatrix,
            StoredLibrary,
            Threat,
        )

        post_migrate.connect(_register_bundled, sender=self, dispatch_uid="library_register_bundled")
        # Requirement nodes come and go with their library; the library's own entry records that.
        auditlog.register(StoredLibrary, exclude_fields=["content"])
        auditlog.register(LoadedLibrary)
        auditlog.register(LibraryDraft, exclude_fields=["content"])
        for model in (Framework, ReferenceControl, Threat, RiskMatrix):
            auditlog.register(model)
