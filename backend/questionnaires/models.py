"""R3-2: quick forms (questionnaires) and the links that send them to people without an account.

A questionnaire holds questions in the R2-4 format (`core.questions`). Sending it makes a request:
a copy of the questions, a link (only the token's SHA-256 is kept), and the answers that come back.
A request may belong to a vendor review: that is the third-party portal.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin, NameDescriptionMixin
from core.models import attachment_name, attachment_storage


class Questionnaire(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    """A reusable form: questions, and a short introduction shown to the person answering."""

    REF_ID_PREFIX: ClassVar[str] = "QF"

    ref_id = models.CharField(max_length=100, blank=True, default="")
    intro = models.TextField(blank=True, default="", max_length=4000)
    questions = models.JSONField(default=list, blank=True)

    class Meta:
        ordering: ClassVar = ["name"]

    def __str__(self) -> str:
        return self.name


class QuestionnaireRequest(AbstractBaseModel, FolderMixin):
    """One sending of a questionnaire, answered through a link."""

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        DRAFT = "draft", "Draft saved"
        SUBMITTED = "submitted", "Submitted"
        RETURNED = "returned", "Sent back for changes"

    EDITABLE: ClassVar[tuple[str, ...]] = ("sent", "draft", "returned")

    questionnaire = models.ForeignKey(
        Questionnaire, null=True, blank=True, on_delete=models.SET_NULL, related_name="requests"
    )
    vendor_review = models.ForeignKey(
        "vendors.VendorReview",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="questionnaire_requests",
    )
    title = models.CharField(max_length=200)
    intro = models.TextField(blank=True, default="", max_length=4000)
    # A copy: changing the questionnaire later never changes what was sent.
    questions = models.JSONField(default=list, blank=True)
    recipient_name = models.CharField(max_length=200, blank=True, default="")
    recipient_email = models.EmailField(max_length=254, blank=True, default="")
    note = models.TextField(blank=True, default="", max_length=2000)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SENT)
    answers = models.JSONField(default=dict, blank=True)
    result = models.CharField(max_length=24, blank=True, default="")
    score = models.IntegerField(null=True, blank=True)
    submitted_by = models.CharField(max_length=200, blank=True, default="")
    submitted_at = models.DateTimeField(null=True, blank=True)
    return_note = models.TextField(blank=True, default="", max_length=2000)

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return self.title

    @property
    def link_state(self) -> str:
        """`open` while it may be answered, `submitted`, or gone: `expired` or `revoked`."""
        from django.utils import timezone

        if self.revoked_at:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "submitted" if self.status == self.Status.SUBMITTED else "open"


class QuestionnaireFile(AbstractBaseModel, FolderMixin):
    """A file the person answering attached to a request."""

    IAM_SCOPE_FIELD: ClassVar[str] = "request"
    MAX_PER_REQUEST: ClassVar[int] = 20

    request = models.ForeignKey(QuestionnaireRequest, on_delete=models.CASCADE, related_name="files")
    attachment = models.FileField(storage=attachment_storage, upload_to=attachment_name, max_length=100)
    filename = models.CharField(max_length=150)
    size = models.PositiveBigIntegerField()
    content_type = models.CharField(max_length=150)
    hash = models.CharField(max_length=64)

    class Meta:
        ordering: ClassVar = ["created_at"]

    def __str__(self) -> str:
        return self.filename


def remove_file_after_delete(sender: Any, instance: QuestionnaireFile, **kwargs: Any) -> None:
    if instance.attachment:
        instance.attachment.delete(save=False)


models.signals.post_delete.connect(remove_file_after_delete, sender=QuestionnaireFile)
