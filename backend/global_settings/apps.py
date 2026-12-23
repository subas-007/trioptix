from django.apps import AppConfig


class GlobalSettingsConfig(AppConfig):
    name = "global_settings"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from global_settings.models import FeatureFlags, GlobalSettings

        auditlog.register(GlobalSettings)
        auditlog.register(FeatureFlags)
