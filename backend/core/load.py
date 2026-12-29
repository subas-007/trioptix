"""P2-4: a large synthetic data set, for measuring list and export times (scripts/load_test.py).

At scale 1: 4 domains, 200 users, 10,000 applied controls, 2,000 assets, 5,000 evidence records
(no files), 50 audits on NIST SP 800-53 Rev. 5 (about 1,000 requirements each, a third answered),
and 1,000 risk scenarios in 20 risk assessments. Everything lives in `Load – *` domains, which
`reset()` removes with the users it made (`@load.test`). Written in bulk: no notifications, no
audit-log entries. Never on a production database (DEMO_DATA_ENABLED gates the command).
"""

from __future__ import annotations

import datetime
import random
from typing import Any

from django.contrib.auth.hashers import make_password
from django.db import transaction

from core import clock
from core.compliance import create_audit
from core.models import (
    AppliedControl,
    Asset,
    ComplianceAssessment,
    Evidence,
    Perimeter,
    RequirementAssessment,
    RiskAssessment,
    RiskScenario,
)
from core.risk import apply_levels
from iam.models import Folder, User, UserGroup
from library import services as library_services
from library.models import Framework, LoadedLibrary, ReferenceControl, StoredLibrary

PREFIX = "Load – "
EMAIL_DOMAIN = "load.test"
FRAMEWORK_URN = "urn:trioptix:risk:library:nist-sp-800-53-rev5"
DOMAINS = 4
BASE = {
    "users": 200,
    "applied_controls": 10_000,
    "assets": 2_000,
    "evidences": 5_000,
    "audits": 50,
    "risk_assessments": 20,
    "risk_scenarios": 1_000,
}
BATCH = 2_000


class LoadError(Exception):
    pass


def present() -> bool:
    return Folder.objects.filter(name__startswith=PREFIX, content_type=Folder.ContentType.DOMAIN).exists()


@transaction.atomic
def reset() -> None:
    folders = list(Folder.objects.filter(name__startswith=PREFIX, content_type=Folder.ContentType.DOMAIN))
    RiskScenario.objects.filter(risk_assessment__folder__in=folders).delete()
    for model in (RiskAssessment, ComplianceAssessment, AppliedControl, Evidence, Asset, Perimeter):
        model.objects.filter(folder__in=folders).delete()
    for folder in folders:
        folder.delete()
    User.objects.filter(email__endswith=f"@{EMAIL_DOMAIN}").delete()


def _library(urn: str) -> LoadedLibrary:
    library = LoadedLibrary.objects.filter(urn=urn).first()
    if library is None:
        stored = StoredLibrary.objects.filter(urn=urn).order_by("-version").first()
        if stored is None:
            library_services.register_bundled()
            stored = StoredLibrary.objects.filter(urn=urn).order_by("-version").first()
        if stored is None:
            raise LoadError(f"The library {urn} is not bundled.")
        library = library_services.import_library(stored)
    return library


def _numbered(model: type[Any], n: int) -> str:
    return f"{model.REF_ID_PREFIX}-{n}"


def seed(scale: float = 1.0, *, seed_value: int = 7) -> dict[str, int]:
    if present():
        raise LoadError("Load data is already there: run with --reset to replace it.")
    rnd = random.Random(seed_value)  # noqa: S311 (repeatable synthetic data, not a secret)
    want = {k: max(1, round(v * scale)) for k, v in BASE.items()}
    today = clock.today()
    from core.demo import _framework_and_matrix  # the demo library's risk matrix

    _, matrix = _framework_and_matrix()
    definition = matrix.json_definition
    framework = Framework.objects.get(library=_library(FRAMEWORK_URN))
    references = list(ReferenceControl.objects.filter(library=framework.library)[:500])

    with transaction.atomic():
        root = Folder.get_root_folder()
        domains = [
            Folder.objects.create(
                name=f"{PREFIX}Domain {d + 1}", parent_folder=root, description="Load test data."
            )
            for d in range(DOMAINS)
        ]
        perimeters = [Perimeter.objects.create(name="Main", ref_id="PER-1", folder=d) for d in domains]

        password = make_password("Load-Test-Pass-2026")
        users = User.objects.bulk_create(
            [
                User(
                    email=f"user{n}@{EMAIL_DOMAIN}",
                    first_name="Load",
                    last_name=f"User {n}",
                    password=password,
                    folder=root,
                )
                for n in range(want["users"])
            ],
            batch_size=BATCH,
        )
        through = UserGroup.users.through
        groups = {d.pk: UserGroup.objects.get(folder=d, name=f"{d.name} - Analyst") for d in domains}
        through.objects.bulk_create(
            [
                through(usergroup_id=groups[domains[n % DOMAINS].pk].pk, user_id=u.pk)
                for n, u in enumerate(users)
            ],
            batch_size=BATCH,
        )

        def spread(total: int) -> list[tuple[Folder, int]]:
            """(domain, its own running number) for each of `total` objects, round robin."""
            return [(domains[n % DOMAINS], n // DOMAINS + 1) for n in range(total)]

        control_statuses = [s for s, _ in AppliedControl.Status.choices]
        controls = AppliedControl.objects.bulk_create(
            [
                AppliedControl(
                    name=f"Control {i}",
                    ref_id=_numbered(AppliedControl, i),
                    folder=d,
                    reference_control=rnd.choice(references) if references and i % 2 else None,
                    category="technical",
                    status=rnd.choice(control_statuses),
                    eta=today + datetime.timedelta(days=rnd.randint(-60, 300)),
                    priority=rnd.randint(1, 4),
                )
                for d, i in spread(want["applied_controls"])
            ],
            batch_size=BATCH,
        )
        assets = Asset.objects.bulk_create(
            [
                Asset(
                    name=f"Asset {i}",
                    ref_id=_numbered(Asset, i),
                    folder=d,
                    type=Asset.Type.PRIMARY if i % 5 == 0 else Asset.Type.SUPPORTING,
                )
                for d, i in spread(want["assets"])
            ],
            batch_size=BATCH,
        )
        evidence_statuses = [s for s, _ in Evidence.Status.choices]
        Evidence.objects.bulk_create(
            [
                Evidence(
                    name=f"Evidence {i}",
                    ref_id=_numbered(Evidence, i),
                    folder=d,
                    status=rnd.choice(evidence_statuses),
                    expiry_date=today + datetime.timedelta(days=rnd.randint(-30, 400)),
                )
                for d, i in spread(want["evidences"])
            ],
            batch_size=BATCH,
        )

    results = [r for r, _ in RequirementAssessment.Result.choices]
    for n in range(want["audits"]):
        with transaction.atomic():
            perimeter = perimeters[n % DOMAINS]
            audit = create_audit(
                {
                    "name": f"Audit {n + 1}",
                    "perimeter": perimeter,
                    "framework": framework,
                    "ref_id": f"CA-{n // DOMAINS + 1}",
                    "status": ComplianceAssessment.Status.IN_PROGRESS,
                }
            )
            answered = list(audit.requirement_assessments.filter(requirement__assessable=True)[::3])
            for ra in answered:
                ra.result = rnd.choice(results)
                ra.status = RequirementAssessment.Status.DONE
            RequirementAssessment.objects.bulk_update(answered, ["result", "status"], batch_size=BATCH)

    with transaction.atomic():
        assessments = [
            RiskAssessment.objects.create(
                name=f"Risk assessment {n + 1}",
                ref_id=f"RA-{n // DOMAINS + 1}",
                folder=perimeters[n % DOMAINS].folder,
                perimeter=perimeters[n % DOMAINS],
                risk_matrix=matrix,
            )
            for n in range(want["risk_assessments"])
        ]
        probabilities = len(definition.get("probability", [])) or 1
        impacts = len(definition.get("impact", [])) or 1
        scenarios = []
        for n in range(want["risk_scenarios"]):
            assessment = assessments[n % len(assessments)]
            scenario = RiskScenario(
                name=f"Scenario {n + 1}",
                ref_id=f"R-{n + 1}",
                risk_assessment=assessment,
                folder=assessment.folder,
                inherent_proba=rnd.randrange(probabilities),
                inherent_impact=rnd.randrange(impacts),
                current_proba=rnd.randrange(probabilities),
                current_impact=rnd.randrange(impacts),
            )
            apply_levels(scenario, definition)
            scenarios.append(scenario)
        RiskScenario.objects.bulk_create(scenarios, batch_size=BATCH)
        by_domain: dict[Any, list[Any]] = {}
        for a in assets:
            by_domain.setdefault(a.folder_id, []).append(a)
        controls_by_domain: dict[Any, list[Any]] = {}
        for c in controls:
            controls_by_domain.setdefault(c.folder_id, []).append(c)
        asset_links, control_links = RiskScenario.assets.through, RiskScenario.applied_controls.through
        asset_links.objects.bulk_create(
            [
                asset_links(riskscenario_id=s.pk, asset_id=a.pk)
                for s in scenarios
                for a in rnd.sample(by_domain[s.risk_assessment.folder_id], 2)
            ],
            batch_size=BATCH,
        )
        control_links.objects.bulk_create(
            [
                control_links(riskscenario_id=s.pk, appliedcontrol_id=c.pk)
                for s in scenarios
                for c in rnd.sample(controls_by_domain[s.risk_assessment.folder_id], 3)
            ],
            batch_size=BATCH,
        )
    return summary()


def summary() -> dict[str, int]:
    folders = Folder.objects.filter(name__startswith=PREFIX, content_type=Folder.ContentType.DOMAIN)
    return {
        "users": User.objects.filter(email__endswith=f"@{EMAIL_DOMAIN}").count(),
        "applied_controls": AppliedControl.objects.filter(folder__in=folders).count(),
        "assets": Asset.objects.filter(folder__in=folders).count(),
        "evidences": Evidence.objects.filter(folder__in=folders).count(),
        "audits": ComplianceAssessment.objects.filter(folder__in=folders).count(),
        "requirement_assessments": RequirementAssessment.objects.filter(folder__in=folders).count(),
        "risk_scenarios": RiskScenario.objects.filter(risk_assessment__folder__in=folders).count(),
    }
