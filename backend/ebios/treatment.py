"""R3-3 EBIOS RM workshop 5: the study's risk assessment, one risk scenario per operational scenario.

The first run creates a risk assessment on the study's perimeter and matrix. Each selected
operational scenario (of a selected strategic scenario) becomes a risk scenario. Its current
probability is the operational scenario's likelihood. Its current impact is the strategic
scenario's severity: its worst selected feared event. The risk scenario takes the scenarios'
assets, the business values of those feared events, the threats, and the applied controls as
existing controls. Running it again updates the ratings of the scenarios it made and adds the
ones that are new; it never deletes a risk scenario.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction

from core import risk
from core.models import RiskAssessment, RiskScenario
from core.services import create_with_ref
from ebios.models import EbiosStudy, OperationalScenario

NAME_TAKEN = (
    "A risk assessment with this study's name and version already exists on the perimeter: "
    "rename the study or its version first."
)
OTHER_MATRIX = "The linked risk assessment uses another risk matrix: unlink it first."
NOTHING_SELECTED = "Select at least one operational scenario first."
QUALIFICATIONS = {str(value) for value in RiskScenario.Qualification.values}


class TreatmentError(Exception):
    pass


@dataclass
class Result:
    risk_assessment: RiskAssessment
    created: int
    updated: int


def _assessment(study: EbiosStudy) -> RiskAssessment:
    ra = study.risk_assessment
    if ra is not None:
        if ra.is_locked:
            raise TreatmentError(risk.LOCKED)
        if ra.risk_matrix_id != study.risk_matrix_id:
            raise TreatmentError(OTHER_MATRIX)
        return ra
    name = study.name
    taken = RiskAssessment.objects.filter(perimeter=study.perimeter, version=study.version)
    if taken.filter(name=name).exists():
        name = f"{study.name} (EBIOS RM)"[:200]
        if taken.filter(name=name).exists():
            raise TreatmentError(NAME_TAKEN)
    ra = create_with_ref(
        RiskAssessment,
        {
            "folder": study.folder,
            "perimeter": study.perimeter,
            "risk_matrix": study.risk_matrix,
            "name": name,
            "version": study.version,
            "status": RiskAssessment.Status.IN_PROGRESS,
            "description": f"Created from the EBIOS RM study {study.ref_id} {study.name}.".replace("  ", " "),
        },
    )
    study.risk_assessment = ra
    study.save(update_fields=["risk_assessment", "updated_at"])
    return ra


def _free_name(ra: RiskAssessment, op: OperationalScenario) -> str:
    taken = {
        n.lower() for n in RiskScenario.objects.filter(risk_assessment=ra).values_list("name", flat=True)
    }
    for candidate in (op.name, f"{op.ref_id} {op.name}".strip()):
        if candidate.lower() not in taken:
            return candidate[:200]
    n = 2
    while f"{op.name} ({n})".lower() in taken:
        n += 1
    return f"{op.name} ({n})"[:200]


def _links(op: OperationalScenario) -> dict[str, Any]:
    events = [fe for fe in op.strategic_scenario.feared_events.all() if fe.is_selected]
    assets = {a.pk: a for a in op.assets.all()}
    for fe in events:
        assets.update({a.pk: a for a in fe.assets.all()})
    qualifications = sorted({q for fe in events for q in (fe.qualifications or []) if q in QUALIFICATIONS})
    return {
        "assets": list(assets.values()),
        "threats": list(op.threats.all()),
        "controls": list(op.applied_controls.all()),
        "qualifications": qualifications,
    }


def apply(study: EbiosStudy) -> Result:
    with transaction.atomic():
        study = (
            EbiosStudy.objects.select_for_update().select_related("perimeter", "risk_matrix").get(pk=study.pk)
        )
        ops = list(
            OperationalScenario.objects.filter(
                study=study, is_selected=True, strategic_scenario__is_selected=True
            )
            .select_related("strategic_scenario", "risk_scenario")
            .prefetch_related(
                "assets", "threats", "applied_controls", "strategic_scenario__feared_events__assets"
            )
            .order_by("ref_id", "created_at")
        )
        if not ops:
            raise TreatmentError(NOTHING_SELECTED)
        ra = _assessment(study)
        created = updated = 0
        for op in ops:
            severity = op.strategic_scenario.gravity
            links = _links(op)
            scenario = (
                op.risk_scenario
                if op.risk_scenario and op.risk_scenario.risk_assessment_id == ra.pk
                else None
            )
            if scenario is None:
                scenario = create_with_ref(
                    RiskScenario,
                    {
                        "risk_assessment": ra,
                        "folder": ra.folder,
                        "name": _free_name(ra, op),
                        "description": op.description,
                        "current_proba": op.likelihood,
                        "current_impact": severity,
                        "qualifications": links["qualifications"],
                        "justification": f"EBIOS RM {study.ref_id}: {op.strategic_scenario.name} → {op.name}"[
                            :2000
                        ],
                        "assets": links["assets"],
                        "threats": links["threats"],
                        "existing_applied_controls": links["controls"],
                    },
                )
                op.risk_scenario = scenario
                op.save(update_fields=["risk_scenario", "updated_at"])
                created += 1
            else:
                scenario.current_proba = op.likelihood
                scenario.current_impact = severity
                scenario.qualifications = sorted({*scenario.qualifications, *links["qualifications"]})
                scenario.save(
                    update_fields=["current_proba", "current_impact", "qualifications", "updated_at"]
                )
                scenario.assets.add(*links["assets"])
                scenario.threats.add(*links["threats"])
                scenario.existing_applied_controls.add(*links["controls"])
                updated += 1
        return Result(ra, created, updated)
