"""Synthetic demo data (Spec §13, FR-PLT-10). Idempotent: a reset removes only what the seed owns —
the `Demo – *` domains (and everything in them) and objects carrying the `demo` label."""

from __future__ import annotations

import datetime
import hashlib
from typing import Any

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction

from core import clock, risk
from core.compliance import create_audit
from core.evidence import add_revision, create_evidence
from core.files import CheckedFile
from core.models import (
    AppliedControl,
    Asset,
    ComplianceAssessment,
    Evidence,
    FilteringLabel,
    Perimeter,
    RequirementAssessment,
    RequirementAssignment,
    RequirementAssignmentEvent,
    RiskAssessment,
    RiskScenario,
    Vulnerability,
)
from core.services import create_with_ref
from iam import rbac
from iam.builtins import ADMINISTRATORS_GROUP
from iam.models import Folder, User, UserGroup
from library import services as library_services
from library.models import Framework, LoadedLibrary, ReferenceControl, RiskMatrix, StoredLibrary, Threat

DEMO_LABEL = "demo"
DEMO_PREFIX = "Demo – "
CORP = f"{DEMO_PREFIX}Corp IT"
CLOUD = f"{DEMO_PREFIX}Cloud Platform"
LIBRARY_URN = "urn:demo:risk:library:demo-security-baseline"
USERS = (
    ("admin@demo.local", "Ada", "Admin"),
    ("manager@demo.local", "Max", "Manager"),
    ("analyst@demo.local", "Ana", "Analyst"),
    ("auditee@demo.local", "Theo", "Auditee"),
    ("reader@demo.local", "Rita", "Reader"),
)
LABELLED = (Perimeter, ComplianceAssessment, AppliedControl, Evidence, Asset, Vulnerability, RiskAssessment)


class DemoError(Exception):
    pass


def present() -> bool:
    return Folder.objects.filter(name__in=[CORP, CLOUD], content_type=Folder.ContentType.DOMAIN).exists()


# --- reset ---------------------------------------------------------------------------------------


def _demo_folders() -> list[Folder]:
    domains = list(
        Folder.objects.filter(content_type=Folder.ContentType.DOMAIN, name__startswith=DEMO_PREFIX)
    )
    ids = {d.pk for d in domains}
    for d in domains:
        ids.update(d.get_descendants().values_list("pk", flat=True))
    return list(Folder.objects.filter(pk__in=ids))


@transaction.atomic
def reset(keep: Any = None) -> None:
    """Delete in dependency order, so PROTECT links (audit → perimeter) never block the domains."""
    folders = _demo_folders()
    label = FilteringLabel.objects.filter(label=DEMO_LABEL).first()

    def owned(model: type[Any]) -> Any:
        qs = model.objects.filter(folder__in=folders)
        if label is not None and any(f.name == "filtering_labels" for f in model._meta.many_to_many):
            qs = model.objects.filter(pk__in=qs.values("pk")) | model.objects.filter(filtering_labels=label)
        return qs.distinct()

    RiskScenario.objects.filter(risk_assessment__in=owned(RiskAssessment)).delete()
    owned(RiskAssessment).delete()
    RequirementAssignment.objects.filter(folder__in=folders).delete()
    owned(ComplianceAssessment).delete()
    from ebios.models import EbiosStudy
    from resilience.models import BusinessImpactAnalysis
    from secops.models import Patch, ThreatIndicator
    from vendors.models import Vendor

    # Studies and impact analyses someone added in a demo domain hold its perimeters (PROTECT).
    for model in (
        EbiosStudy,
        BusinessImpactAnalysis,
        Vendor,
        Patch,
        ThreatIndicator,
        Vulnerability,
        AppliedControl,
        Evidence,
        Asset,
        Perimeter,
    ):
        owned(model).delete()
    for folder in sorted(folders, key=lambda f: -len(list(f.get_ancestors()))):
        folder.delete()
    # `keep`: the person reloading the demo, when signed in as a demo account. The deletions above
    # are logged with them as the actor, so deleting them too breaks the audit log's link; the seed
    # reuses their account and resets its password.
    users = User.objects.filter(email__endswith="@demo.local")
    if keep is not None:
        users = users.exclude(pk=keep.pk)
    users.delete()


# --- seed ----------------------------------------------------------------------------------------


def _users(password: str) -> dict[str, User]:
    users: dict[str, User] = {}
    for email, first, last in USERS:
        user = User.objects.filter(email=email).first() or User.objects.create_user(email=email)
        user.first_name, user.last_name, user.is_active = first, last, True
        user.set_password(password)
        user.save()
        users[email.split("@")[0]] = user
    return users


def _grant(user: User, domain: Folder, role: str) -> None:
    UserGroup.objects.get(folder=domain, name=f"{domain.name} - {role}").users.add(user)
    rbac.clear_cache(user)


def _framework_and_matrix() -> tuple[Framework, RiskMatrix]:
    library = LoadedLibrary.objects.filter(urn=LIBRARY_URN).first()
    if library is None:
        stored = StoredLibrary.objects.filter(urn=LIBRARY_URN).order_by("-version").first()
        if stored is None:
            library_services.register_bundled()
            stored = StoredLibrary.objects.get(urn=LIBRARY_URN)
        library = library_services.import_library(stored)
    return Framework.objects.get(library=library), RiskMatrix.objects.get(library=library)


def _pdf(title: str) -> bytes:
    """A minimal valid one-page PDF with a line of text."""
    text = title.replace("(", "").replace(")", "")
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def _attach(evidence: Evidence, filename: str, content: bytes, content_type: str) -> None:
    checked = CheckedFile(
        content_type=content_type,
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        filename=filename,
    )
    add_revision(
        evidence, upload=ContentFile(content, name=filename), checked=checked, observation="Demo file"
    )


R = RequirementAssessment.Result
# ~60 % of the selected requirements answered, with every result present (Spec §13).
AUDIT_RESULTS = (
    R.COMPLIANT,
    R.COMPLIANT,
    R.PARTIALLY_COMPLIANT,
    R.NON_COMPLIANT,
    R.COMPLIANT,
    R.NOT_APPLICABLE,
    R.PARTIALLY_COMPLIANT,
)

CONTROLS = (
    # name, reference control ref_id, status, eta offset (days), effort, impact, priority
    ("Multi-factor authentication", "RC-MFA", "active", None, "M", 5, 1),
    ("Quarterly access review", "RC-ARV", "in_progress", -20, "S", 4, 2),  # overdue
    ("Information security policy", "RC-POL", "active", None, "S", 3, 3),
    ("Asset inventory", "RC-INV", "to_do", -5, "M", 3, 2),  # overdue
    ("Awareness training", "RC-AWR", "to_do", 12, "S", 3, 3),
    ("Patch management", "RC-PAT", "in_progress", -40, "L", 5, 1),  # overdue
    ("Badge access to server room", "RC-PHY", "active", None, "M", 2, 4),
    ("Central logging", "RC-LOG", "to_do", 25, "L", 4, 2),
    ("Incident response plan", "RC-IRP", "on_hold", 90, "M", 4, 3),
    ("Backup and restore tests", "RC-BKP", "active", None, "M", 5, 1),
    ("Endpoint detection", None, "to_do", 60, "XL", 4, 2),
    ("Cloud configuration review", None, "degraded", None, "S", 3, 3),
)

ASSETS = (
    # name, type, parents, criticality, objectives (primary only)
    ("Customer data", "PR", (), 4, {"confidentiality": 4, "integrity": 3, "availability": 2, "privacy": 4}),
    ("Payroll process", "PR", (), 3, {"confidentiality": 3, "integrity": 4, "availability": 2}),
    ("Online shop", "PR", (), 4, {"integrity": 3, "availability": 4}),
    ("CRM application", "SP", ("Customer data", "Online shop"), 3, None),
    ("HR application", "SP", ("Payroll process",), 3, None),
    ("Database cluster", "SP", ("CRM application", "HR application"), 4, None),
    ("Kubernetes cluster", "SP", ("Online shop",), 4, None),
    ("Staff laptops", "SP", ("CRM application",), 2, None),
)

SCENARIOS = (
    # name, assets, threat ref_ids, (inherent p,i), (current p,i), (residual p,i), treatment
    (
        "Ransomware encrypts the database",
        ("Database cluster",),
        ("T-RANS",),
        (4, 4),
        (4, 4),
        (2, 3),
        "mitigate",
    ),
    ("Stolen admin credentials", ("CRM application",), ("T-CRED",), (4, 3), (3, 3), (1, 3), "mitigate"),
    (
        "Phishing of payroll staff",
        ("Payroll process", "Staff laptops"),
        ("T-PHSH",),
        (3, 3),
        (3, 2),
        (1, 2),
        "mitigate",
    ),
    ("Misconfigured cloud storage", ("Kubernetes cluster",), ("T-MCFG",), (3, 4), (2, 2), (1, 2), "mitigate"),
    ("Insider copies customer data", ("Customer data",), ("T-INSD",), (2, 4), (1, 3), (1, 3), "accept"),
    ("Shop outage at peak season", ("Online shop",), ("T-OUTG",), (3, 3), (2, 1), (2, 1), "accept"),
    ("Laptop theft", ("Staff laptops",), ("T-CRED",), (2, 2), (1, 1), (1, 1), "transfer"),
    ("Payroll data error", ("HR application",), (), (1, 2), (0, 2), (0, 2), "open"),
)


def _objectives(values: dict[str, int] | None) -> dict[str, Any]:
    if not values:
        return {}
    return {"objectives": {k: {"value": v, "is_enabled": True} for k, v in values.items()}}


@transaction.atomic
def seed(*, reset_first: bool = False, keep: Any = None) -> dict[str, int]:
    password = settings.DEMO_PASSWORD
    if not password:
        raise DemoError("Set DEMO_PASSWORD to load demo data.")
    if reset_first:
        reset(keep)
    elif present():
        return summary()

    today = clock.today()
    root = Folder.get_root_folder()
    label, _ = FilteringLabel.objects.get_or_create(label=DEMO_LABEL, defaults={"folder": root})
    corp = Folder.objects.create(name=CORP, parent_folder=root, description="Synthetic demo domain.")
    cloud = Folder.objects.create(name=CLOUD, parent_folder=root, description="Synthetic demo domain.")
    users = _users(password)
    UserGroup.objects.get(name=ADMINISTRATORS_GROUP, builtin=True).users.add(users["admin"])
    _grant(users["manager"], corp, "Domain manager")
    _grant(users["analyst"], corp, "Analyst")
    _grant(users["analyst"], cloud, "Analyst")
    _grant(users["auditee"], corp, "Auditee")
    _grant(users["reader"], cloud, "Reader")

    def labelled(model: type[Any], **data: Any) -> Any:
        return create_with_ref(model, {**data, "filtering_labels": [label]})

    office = labelled(Perimeter, name="Office network", folder=corp, lc_status="in_prod")
    cluster = labelled(Perimeter, name="Production cluster", folder=cloud, lc_status="in_prod")
    framework, matrix = _framework_and_matrix()

    # Controls first: audits and scenarios link them.
    references = {rc.ref_id: rc for rc in ReferenceControl.objects.filter(library=framework.library)}
    controls: dict[str, AppliedControl] = {}
    for name, ref, status, eta, effort, impact, priority in CONTROLS:
        folder = cloud if name.startswith("Cloud") or name == "Endpoint detection" else corp
        controls[name] = labelled(
            AppliedControl,
            name=name,
            folder=folder,
            reference_control=references.get(ref) if ref else None,
            category=references[ref].category if ref else "technical",
            status=status,
            eta=today + datetime.timedelta(days=eta) if eta is not None else None,
            effort=effort,
            control_impact=impact,
            priority=priority,
            owner=[users["manager"]],
        )

    evidences: list[Evidence] = []
    for n, (name, expiry) in enumerate(
        (
            ("MFA enrolment report", 200),
            ("Access review minutes", 120),
            ("Security policy v3", -30),  # expired
            ("Asset register export", 15),
            ("Training attendance", 400),
            ("Patch compliance report", -2),  # expired
            ("Backup restore test log", 60),
            ("Server room badge log", None),
        )
    ):
        evidence = create_evidence(
            {
                "name": name,
                "folder": corp,
                "status": "approved" if n % 3 else "in_review",
                "expiry_date": today + datetime.timedelta(days=expiry) if expiry is not None else None,
                "owner": [users["analyst"]],
                "filtering_labels": [label],
            }
        )
        if n % 2:
            _attach(
                evidence,
                f"{name.lower().replace(' ', '-')}.txt",
                f"{name}\nSynthetic demo file.\n".encode(),
                "text/plain",
            )
        else:
            _attach(evidence, f"{name.lower().replace(' ', '-')}.pdf", _pdf(name), "application/pdf")
        evidences.append(evidence)

    audit = create_audit(
        {
            "name": f"{DEMO_PREFIX}Baseline audit",
            "perimeter": office,
            "framework": framework,
            "status": ComplianceAssessment.Status.IN_PROGRESS,
            "due_date": today + datetime.timedelta(days=45),
            "authors": [users["manager"]],
            "reviewers": [users["analyst"]],
            "filtering_labels": [label],
        }
    )
    create_audit(
        {
            "name": f"{DEMO_PREFIX}Cloud audit",
            "perimeter": cluster,
            "framework": framework,
            "due_date": today + datetime.timedelta(days=90),
            "authors": [users["analyst"]],
            "filtering_labels": [label],
        }
    )
    ras = list(
        audit.requirement_assessments.filter(requirement__assessable=True, selected=True)
        .select_related("requirement")
        .order_by("requirement__order_id")
    )
    for ra, result in zip(ras, AUDIT_RESULTS, strict=False):
        ra.result = result
        ra.status = (
            RequirementAssessment.Status.DONE
            if result == R.COMPLIANT
            else RequirementAssessment.Status.IN_PROGRESS
        )
        ra.observation = "Justified for the demo." if result == R.NOT_APPLICABLE else "Demo observation."
        ra.save()
        linked = [
            c
            for c in controls.values()
            if c.reference_control and c.reference_control in ra.requirement.reference_controls.all()
        ]
        ra.applied_controls.set(linked)
    for ra, evidence in zip(ras[:6], evidences, strict=False):
        ra.evidences.add(evidence)

    # Assignments for the auditee: one submitted (all answered), one in progress (none answered yet).
    def assignment(status: str, items: list[RequirementAssessment], events: tuple[str, ...]) -> None:
        obj = RequirementAssignment.objects.create(compliance_assessment=audit, folder=corp, status=status)
        obj.assignees.set([users["auditee"]])
        obj.requirement_assessments.set(items)
        for event in events:
            RequirementAssignmentEvent.objects.create(
                assignment=obj, event_type=event, event_actor=users["manager"]
            )

    S = RequirementAssignment.Status
    assignment(S.SUBMITTED, ras[:2], (S.DRAFT, S.IN_PROGRESS, S.SUBMITTED))
    assignment(S.IN_PROGRESS, ras[len(AUDIT_RESULTS) : len(AUDIT_RESULTS) + 3], (S.DRAFT, S.IN_PROGRESS))

    assets: dict[str, Asset] = {}
    for name, kind, parents, criticality, objectives in ASSETS:
        folder = cloud if name in {"Kubernetes cluster", "Online shop"} else corp
        assets[name] = labelled(
            Asset,
            name=name,
            folder=folder,
            type=kind,
            criticality=criticality,
            security_objectives=_objectives(objectives),
            disaster_recovery_objectives={
                "objectives": {"rpo": {"value": 3600}, "rto": {"value": 14400}, "mtd": {"value": 86400}}
            }
            if kind == "PR"
            else {},
            owner=[users["manager"]],
            parent_assets=[assets[p] for p in parents],
        )

    vulnerability = labelled(
        Vulnerability,
        name="Outdated TLS on the shop",
        folder=cloud,
        status="exploitable",
        severity=2,
        cvss_score=7.4,
        detected_at=today - datetime.timedelta(days=12),
        references=[
            {"ref_id": "CVE-2026-00001", "reference_link": "", "is_cve": True, "is_kev": False},
        ],
        assets=[assets["Online shop"]],
    )
    _secops(labelled, corp, cloud, assets, vulnerability, today)
    _vendors(labelled, corp, cloud, users, today)

    assessment = labelled(
        RiskAssessment,
        name=f"{DEMO_PREFIX}Risk assessment",
        perimeter=office,
        folder=corp,
        risk_matrix=matrix,
        status=RiskAssessment.Status.IN_PROGRESS,
        authors=[users["manager"]],
    )
    threats = {t.ref_id: t for t in Threat.objects.filter(library=framework.library)}
    existing = [controls["Multi-factor authentication"], controls["Backup and restore tests"]]
    for name, scenario_assets, threat_refs, inherent, current, residual, treatment in SCENARIOS:
        scenario = create_with_ref(
            RiskScenario,
            {
                "risk_assessment": assessment,
                "folder": corp,
                "name": name,
                "inherent_proba": inherent[0],
                "inherent_impact": inherent[1],
                "current_proba": current[0],
                "current_impact": current[1],
                "residual_proba": residual[0],
                "residual_impact": residual[1],
                "treatment": treatment,
                "strength_of_knowledge": 1,
                "assets": [assets[a] for a in scenario_assets],
                "threats": [threats[t] for t in threat_refs],
                "existing_applied_controls": existing if treatment == "mitigate" else [],
                "owner": [users["manager"]],
            },
        )
        if name.startswith("Ransomware"):
            scenario.applied_controls.set([controls["Endpoint detection"], controls["Patch management"]])
        if name.startswith("Misconfigured"):
            scenario.vulnerabilities.set([vulnerability])
    risk.recompute(assessment.risk_scenarios.all())
    _fair(assessment)
    _risk_history([corp, cloud], today)
    return summary()


def _est(low: float, likely: float, high: float) -> dict[str, float]:
    return {"min": low, "likely": likely, "max": high}


# Release 3: illustrative FAIR estimates (made-up demo figures, in the workspace currency).
FAIR_ESTIMATES = {
    "Ransomware encrypts the database": {
        "current": {
            "tef": _est(1, 3, 8),
            "vulnerability": _est(5, 15, 30),
            "primary_loss": _est(50_000, 250_000, 1_500_000),
            "secondary_probability": _est(20, 40, 60),
            "secondary_loss": _est(20_000, 150_000, 800_000),
        },
        "residual": {
            "tef": _est(1, 3, 8),
            "vulnerability": _est(1, 4, 10),
            "primary_loss": _est(30_000, 120_000, 600_000),
            "secondary_probability": _est(10, 25, 40),
            "secondary_loss": _est(10_000, 80_000, 400_000),
        },
    },
    "Stolen admin credentials": {
        "current": {"lef": _est(0.1, 0.4, 1.5), "primary_loss": _est(10_000, 80_000, 500_000)},
        "residual": {"lef": _est(0.02, 0.1, 0.4), "primary_loss": _est(10_000, 60_000, 300_000)},
    },
    "Phishing of payroll staff": {
        "current": {
            "tef": _est(20, 50, 120),
            "vulnerability": _est(1, 3, 6),
            "primary_loss": _est(2_000, 15_000, 90_000),
        },
    },
}


def _fair(assessment: RiskAssessment) -> None:
    from core import fair
    from global_settings.models import GlobalSettings

    currency = str(GlobalSettings.load().value.get("currency") or "")
    for scenario in assessment.risk_scenarios.filter(name__in=FAIR_ESTIMATES):
        scenario.fair = fair.analyse(scenario.pk, FAIR_ESTIMATES[scenario.name], currency)
        scenario.save(update_fields=["fair"])


# Release 2 (request 4): findings of different ages for the aging chart, patches, indicators.
VULNS = (
    # name, domain, status, severity, cvss, days since detected
    ("OpenSSL heap overflow on the VPN", "corp", "exploitable", 3, 9.1, 4),
    ("Weak SSH ciphers on bastion hosts", "cloud", "potential", 1, 5.3, 23),
    ("Unpatched hypervisor", "corp", "exploitable", 2, 7.8, 47),
    ("Default SNMP community", "corp", "mitigated", 1, 4.3, 80),
    ("Legacy SMBv1 on file server", "corp", "fixed", 2, 8.1, 140),
)
PATCHES = (
    # name, vendor, product, status, severity, released (days ago), due (days from today)
    ("KB5048667 cumulative update", "Microsoft", "Windows Server 2022", "deployed", 2, 40, -25),
    ("OpenSSL 3.4.1", "OpenSSL", "openssl", "scheduled", 3, 6, 4),
    ("ESXi 8.0 U3c", "Broadcom", "VMware ESXi", "approved", 2, 18, -3),
    ("Kernel 6.12.9", "Linux", "kernel", "pending", 1, 9, 21),
    ("Chrome 132 stable", "Google", "Chrome", "deployed", 1, 30, -20),
    ("Firmware 7.2.4", "Fortinet", "FortiGate", "failed", 3, 12, -2),
)
INDICATORS = (
    # name, type, value, confidence, severity, status
    ("Botnet C2 address", "ip", "203.0.113.45", "high", 3, "active"),
    ("Phishing domain", "domain", "login-payrol1.example", "medium", 2, "active"),
    (
        "Loader sample",
        "hash",
        "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        "high",
        2,
        "under_review",
    ),
    ("Old scanner range", "ip", "198.51.100.0/24", "low", 0, "expired"),
)


def _secops(
    labelled: Any, corp: Folder, cloud: Folder, assets: dict[str, Any], first: Any, today: Any
) -> None:
    from secops.models import Patch, ThreatIndicator

    domains = {"corp": corp, "cloud": cloud}
    vulns = [first]
    for name, dom, status, severity, cvss, age in VULNS:
        vulns.append(
            labelled(
                Vulnerability,
                name=name,
                folder=domains[dom],
                status=status,
                severity=severity,
                cvss_score=cvss,
                detected_at=today - datetime.timedelta(days=age),
            )
        )
    for i, (name, vendor, product, status, severity, released, due) in enumerate(PATCHES):
        labelled(
            Patch,
            name=name,
            folder=corp if i % 3 else cloud,
            vendor=vendor,
            product=product,
            status=status,
            severity=severity,
            release_date=today - datetime.timedelta(days=released),
            due_date=today + datetime.timedelta(days=due),
            deployed_date=today - datetime.timedelta(days=released // 2) if status == "deployed" else None,
            vulnerabilities=[vulns[1]] if name.startswith("OpenSSL") else [],
        )
    for name, kind, value, confidence, severity, status in INDICATORS:
        labelled(
            ThreatIndicator,
            name=name,
            folder=corp,
            indicator_type=kind,
            value=value,
            confidence=confidence,
            severity=severity,
            status=status,
            source="Demo feed",
            first_seen=today - datetime.timedelta(days=30),
            last_seen=today - datetime.timedelta(days=2),
        )


# Release 2 (request 6): vendors in every tier and state, so the KPIs and alerts have something to say.
VENDORS = (
    # name, domain, category, tier, data, score, frequency, approved (days ago), contract end (days)
    ("Northwind Payroll", "corp", "saas", "critical", "restricted", 72, "semi_annual", 200, 45),
    ("Contoso Cloud", "cloud", "cloud", "critical", "confidential", 38, "annual", 120, 400),
    ("Fabrikam Managed SOC", "corp", "it_services", "high", "confidential", 55, "annual", 380, 180),
    ("Tailspin Couriers", "corp", "logistics", "medium", "internal", 30, "annual", 90, 20),
    ("Adatum Legal", "corp", "professional", "low", "confidential", 15, "annual", None, 700),
    ("Litware Print", "cloud", "hardware", "low", "public", 10, "annual", 300, -10),
)


def _vendors(labelled: Any, corp: Folder, cloud: Folder, users: dict[str, User], today: Any) -> None:
    from vendors.models import Vendor, VendorFinding, VendorReview

    domains = {"corp": corp, "cloud": cloud}
    made = {}
    for name, dom, category, tier, data, score, frequency, approved, ends in VENDORS:
        vendor = labelled(
            Vendor,
            name=name,
            folder=domains[dom],
            category=category,
            criticality=tier,
            data_classification=data,
            risk_score=score,
            review_frequency=frequency,
            contract_start=today - datetime.timedelta(days=500),
            contract_end=today + datetime.timedelta(days=ends),
            owner=[users["manager"]],
        )
        made[name] = vendor
        if approved is not None:
            create_with_ref(
                VendorReview,
                {
                    "vendor": vendor,
                    "folder": vendor.folder,
                    "name": "Previous review",
                    "status": VendorReview.Status.APPROVED,
                    "completed_date": today - datetime.timedelta(days=approved),
                    "evidence_refs": [
                        {"kind": "soc2", "reference": "SOC 2 Type II", "valid_until": None},
                        {"kind": "dpa", "reference": "Signed DPA", "valid_until": None},
                    ],
                    "conclusion": "Approved with no conditions.",
                },
            )
    current = create_with_ref(
        VendorReview,
        {
            "vendor": made["Fabrikam Managed SOC"],
            "folder": corp,
            "name": f"{today.year} annual review",
            "status": VendorReview.Status.REMEDIATION_REQUIRED,
            "due_date": today + datetime.timedelta(days=14),
            "reviewers": [users["analyst"]],
            "evidence_refs": [
                {"kind": "iso27001", "reference": "ISO/IEC 27001 certificate", "valid_until": None},
                {"kind": "pentest", "reference": "External pentest summary", "valid_until": None},
            ],
        },
    )
    for name, vendor, severity, days in (
        ("No MFA on the analyst console", "Fabrikam Managed SOC", 2, 10),
        ("Log retention below 12 months", "Fabrikam Managed SOC", 1, -5),
        ("Sub-processor list not shared", "Northwind Payroll", 1, 30),
    ):
        create_with_ref(
            VendorFinding,
            {
                "vendor": made[vendor],
                "folder": made[vendor].folder,
                "review": current if vendor == "Fabrikam Managed SOC" else None,
                "name": name,
                "severity": severity,
                "due_date": today + datetime.timedelta(days=days),
                "owner": [users["manager"]],
            },
        )


def _count(label: str, folders: list[Folder]) -> int:
    from django.apps import apps

    return int(apps.get_model(label).objects.filter(folder__in=folders).count())


HISTORY_DAYS = 365


def _risk_history(folders: list[Folder], today: Any) -> None:
    """A synthetic year of risk counts ending at today's (release 2, request 7), so the trend chart
    has a shape on a fresh install: more scenarios unrated and more of them high further back, in
    steps, as a programme that is being worked would show. Today itself is always counted live."""
    from core.executive import risk_counts
    from core.models import RiskSnapshot

    now = risk_counts(RiskScenario.objects.filter(risk_assessment__folder__in=folders))
    rows = []
    for days_back in range(1, HISTORY_DAYS + 1):
        day = today - datetime.timedelta(days=days_back)
        for folder, (n, rated, high) in now.items():
            older = days_back // 120  # a scenario added every four months
            scenarios = max(1, n - older)
            unrated = min(scenarios, (n - rated) + days_back // 150)
            extra_high = days_back // 60 + (1 if days_back % 30 < 7 else 0)
            rows.append(
                RiskSnapshot(
                    date=day,
                    folder_id=folder,
                    scenarios=scenarios,
                    rated=scenarios - unrated,
                    high=min(scenarios - unrated, high + extra_high),
                )
            )
    RiskSnapshot.objects.bulk_create(rows, ignore_conflicts=True)


def summary() -> dict[str, int]:
    folders = _demo_folders()
    return {
        "domains": sum(1 for f in folders if f.content_type == Folder.ContentType.DOMAIN),
        "users": User.objects.filter(email__endswith="@demo.local").count(),
        "audits": ComplianceAssessment.objects.filter(folder__in=folders).count(),
        "assignments": RequirementAssignment.objects.filter(folder__in=folders).count(),
        "applied_controls": AppliedControl.objects.filter(folder__in=folders).count(),
        "evidences": Evidence.objects.filter(folder__in=folders).count(),
        "assets": Asset.objects.filter(folder__in=folders).count(),
        "vulnerabilities": Vulnerability.objects.filter(folder__in=folders).count(),
        "patches": _count("secops.Patch", folders),
        "threat_indicators": _count("secops.ThreatIndicator", folders),
        "vendors": _count("vendors.Vendor", folders),
        "vendor_findings": _count("vendors.VendorFinding", folders),
        "risk_assessments": RiskAssessment.objects.filter(folder__in=folders).count(),
        "risk_scenarios": RiskScenario.objects.filter(folder__in=folders).count(),
        "risk_snapshot_days": _count_days(folders),
        "fair_scenarios": RiskScenario.objects.filter(folder__in=folders, fair__isnull=False).count(),
    }


def _count_days(folders: list[Folder]) -> int:
    from core.models import RiskSnapshot

    return RiskSnapshot.objects.filter(folder__in=folders).values("date").distinct().count()
