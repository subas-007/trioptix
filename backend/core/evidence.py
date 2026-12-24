"""Evidence services (Spec §6.6; FR-EVD-01…05)."""

from __future__ import annotations

import datetime
from typing import Any

from django.db import transaction
from django.db.models import Max
from django.db.models.functions import Lower

from core import clock
from core.files import CheckedFile
from core.models import Evidence, EvidenceRevision
from core.services import next_ref_id


class ZipTooLarge(Exception):
    """The files of a zip export would pass EVIDENCE_ZIP_MAX_MB (R2-6)."""


def effective_status(
    status: str, expiry_date: datetime.date | None, today: datetime.date | None = None
) -> str:
    """FR-EVD-01 / OQ-19: shown as `expired` once expiry_date < today; the stored status is untouched."""
    today = today or clock.today()
    if expiry_date is not None and expiry_date < today:
        return Evidence.Status.EXPIRED
    return status


def name_taken(folder_id: Any, name: str, exclude_pk: Any = None) -> bool:
    qs = Evidence.objects.annotate(lname=Lower("name")).filter(folder_id=folder_id, lname=name.lower())
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


@transaction.atomic
def create_evidence(data: dict[str, Any]) -> Evidence:
    many = {k: data.pop(k) for k in ("owner", "filtering_labels") if k in data}
    evidence = Evidence(**data)
    if not evidence.ref_id:
        evidence.ref_id = next_ref_id(Evidence, evidence.folder_id, Evidence.REF_ID_PREFIX)
    evidence.save()
    for name, values in many.items():
        getattr(evidence, name).set(values)
    return evidence


@transaction.atomic
def add_revision(
    evidence: Evidence,
    *,
    upload: Any = None,
    checked: CheckedFile | None = None,
    link: str = "",
    observation: str = "",
) -> EvidenceRevision:
    """FR-EVD-02: the next version under a lock on the evidence row, so two uploads never collide."""
    Evidence.objects.select_for_update().filter(pk=evidence.pk).values_list("pk", flat=True).get()
    highest = evidence.revisions.aggregate(v=Max("version"))["v"] or 0
    revision = EvidenceRevision(
        evidence=evidence,
        folder_id=evidence.folder_id,
        version=highest + 1,
        link=link,
        observation=observation,
    )
    if upload is not None and checked is not None:
        revision.filename = checked.filename
        revision.hash = checked.sha256
        revision.size = checked.size
        revision.content_type = checked.content_type
        revision.attachment.save(checked.filename, upload, save=False)
    try:
        revision.save()
    except Exception:
        if revision.attachment:
            revision.attachment.delete(save=False)
        raise
    return revision


def remove_file_after_delete(sender: Any, instance: EvidenceRevision, **kwargs: Any) -> None:
    """post_delete (direct or cascaded): the stored file goes once the deletion is committed."""
    name = instance.attachment.name if instance.attachment else ""
    if name:
        storage = instance.attachment.storage
        transaction.on_commit(lambda: storage.delete(name))
