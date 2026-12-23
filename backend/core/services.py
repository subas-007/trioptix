"""Domain services shared across models."""

from __future__ import annotations

import re
from typing import Any

from django.db import models, transaction

from iam.models import Folder


def next_ref_id(model: type[models.Model], folder: Folder | Any, prefix: str) -> str:
    """LG-24 / ADR-0005: PREFIX-(max(n)+1) per (model, folder), under a lock on the folder row.

    Must be called inside the transaction that saves the object.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("next_ref_id() must run inside transaction.atomic()")
    folder_id = folder.pk if isinstance(folder, Folder) else folder
    Folder.objects.select_for_update().filter(pk=folder_id).values_list("pk", flat=True).get()
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
    existing = model.objects.filter(  # type: ignore[attr-defined]
        folder_id=folder_id, ref_id__startswith=f"{prefix}-"
    ).values_list("ref_id", flat=True)
    highest = max((int(m.group(1)) for r in existing if (m := pattern.match(r))), default=0)
    return f"{prefix}-{highest + 1}"


@transaction.atomic
def create_with_ref(model: type[models.Model], data: dict[str, Any]) -> Any:
    """Create an object with its ref_id (ADR-0005), then set its many-to-many links."""
    many_names = {f.name for f in model._meta.many_to_many}
    many = {k: data.pop(k) for k in list(data) if k in many_names}
    obj: Any = model(**data)
    prefix = getattr(model, "REF_ID_PREFIX", None)
    if prefix and not obj.ref_id:
        obj.ref_id = next_ref_id(model, obj.folder_id, prefix)
    obj.save()
    for name, values in many.items():
        getattr(obj, name).set(values)
    return obj
