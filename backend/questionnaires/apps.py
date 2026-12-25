from django.apps import AppConfig


class QuestionnairesConfig(AppConfig):
    """R3-2: quick forms sent by link, and the third-party portal built on them."""

    name = "questionnaires"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from auditlog.registry import auditlog

        from questionnaires.models import Questionnaire, QuestionnaireRequest

        auditlog.register(Questionnaire)
        auditlog.register(
            QuestionnaireRequest,
            include_fields=["status", "revoked_at", "submitted_at", "return_note", "recipient_email"],
        )
