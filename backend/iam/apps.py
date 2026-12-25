from __future__ import annotations

from typing import Any

from django.apps import AppConfig, apps
from django.core import checks
from django.db.models.signals import post_migrate, post_save, pre_save

SCOPED_APPS = ("iam", "core", "global_settings", "library")


@checks.register(checks.Tags.models)
def check_iam_scope(app_configs: Any = None, **_: Any) -> list[checks.CheckMessage]:
    """FR-IAM-17: every model has a `folder` or declares IAM_SCOPE_FIELD."""
    errors: list[checks.CheckMessage] = []
    for model in apps.get_models():
        if model._meta.app_label not in SCOPED_APPS or model._meta.auto_created:
            continue
        has_folder = any(f.name == "folder" for f in model._meta.get_fields())
        if not has_folder and not hasattr(model, "IAM_SCOPE_FIELD"):
            errors.append(
                checks.Error(
                    f"{model._meta.label} has neither a folder FK nor IAM_SCOPE_FIELD.",
                    id="iam.E001",
                    obj=model,
                )
            )
    return errors


def _on_folder_saved(sender: Any, instance: Any, created: bool, **_: Any) -> None:
    from iam.builtins import DOMAIN_GROUP_ROLES, create_domain_groups

    if instance.content_type != instance.ContentType.DOMAIN:
        return
    if created:
        create_domain_groups(instance)
        return
    old_name = getattr(instance, "_old_name", None)
    if old_name and old_name != instance.name:
        from iam.models import UserGroup

        for role_name in DOMAIN_GROUP_ROLES:
            UserGroup.objects.filter(folder=instance, builtin=True, name=f"{old_name} - {role_name}").update(
                name=f"{instance.name} - {role_name}"
            )


def _remember_folder_name(sender: Any, instance: Any, **_: Any) -> None:
    if instance.pk and not instance._state.adding:
        instance._old_name = sender.objects.filter(pk=instance.pk).values_list("name", flat=True).first()


def _on_user_saved(sender: Any, instance: Any, **_: Any) -> None:
    """FR-AUTH-12: an inactive user has no live tokens."""
    if not instance.is_active:
        from knox.models import AuthToken

        AuthToken.objects.filter(user=instance).delete()


class IamConfig(AppConfig):
    name = "iam"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from iam.builtins import sync_builtin_roles
        from iam.models import Folder, Role, RoleAssignment, User, UserGroup

        post_migrate.connect(sync_builtin_roles, dispatch_uid="iam_sync_builtin_roles")
        pre_save.connect(_remember_folder_name, sender=Folder, dispatch_uid="iam_folder_pre")
        post_save.connect(_on_folder_saved, sender=Folder, dispatch_uid="iam_folder_post")
        post_save.connect(_on_user_saved, sender=User, dispatch_uid="iam_user_post")
        for model in (Folder, UserGroup, Role):
            auditlog.register(model)
        auditlog.register(User, exclude_fields=["password", "last_login"], m2m_fields={"user_groups"})
        auditlog.register(RoleAssignment, m2m_fields={"perimeter_folders"})
        # R3-1: second factors come and go in the audit log; secrets never enter it.
        from iam.models import ScimToken, SecurityKey, SignInSettings, TotpDevice

        auditlog.register(TotpDevice, include_fields=["user", "confirmed_at"])
        auditlog.register(SecurityKey, include_fields=["user", "name"])
        auditlog.register(SignInSettings, exclude_fields=["oidc_secret_sealed"])
        auditlog.register(ScimToken, include_fields=["name", "created_by"])
