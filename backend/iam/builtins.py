"""Builtin roles, groups and the §6.2 permission matrix.

The matrix is data. `sync_builtin_roles()` runs after every migrate and attaches the
permissions that exist so far; models added in later phases pick up their rows then.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import Permission
from django.db import transaction

ADMINISTRATOR = "Administrator"
DOMAIN_MANAGER = "Domain manager"
ANALYST = "Analyst"
APPROVER = "Approver"
READER = "Reader"
AUDITEE = "Auditee"
BUILTIN_ROLES = (ADMINISTRATOR, DOMAIN_MANAGER, ANALYST, APPROVER, READER, AUDITEE)
DOMAIN_GROUP_ROLES = (DOMAIN_MANAGER, ANALYST, READER, APPROVER, AUDITEE)
ADMINISTRATORS_GROUP = "Administrators"

REFERENTIAL = (
    "framework",
    "requirementnode",
    "referencecontrol",
    "threat",
    "riskmatrix",
    "storedlibrary",
    "loadedlibrary",
    "requirementmappingset",
)

# model_name -> {role: verbs}. Letters: V view, A add, C change, D delete.
# Auditee rows omit CA/RA/Evidence/RequirementAssignment: assignment-only (ADR-0004).
MATRIX: dict[str, dict[str, str]] = {
    "folder": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VC",
        ANALYST: "V",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    "perimeter": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    # Auditee: self only (rbac rule), so no view_user (ADR-0008).
    "user": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "V", ANALYST: "V", APPROVER: "V", READER: "V"},
    "usergroup": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VC", ANALYST: "V"},
    "roleassignment": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VC", ANALYST: "V"},
    "role": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "V", ANALYST: "V", APPROVER: "V", READER: "V"},
    **{
        m: {
            ADMINISTRATOR: "VACD",
            DOMAIN_MANAGER: "V",
            ANALYST: "V",
            APPROVER: "V",
            READER: "V",
            AUDITEE: "V",
        }
        for m in REFERENTIAL
    },
    # OQ-21 (PO, 2026-12-22): Domain managers and Analysts keep local reference controls and threats.
    # Their grants are on domains, so add/change/delete reach domains only, never root. Objects loaded
    # from a library stay read-only for everyone (LG-05, WBS 2.1).
    **{
        m: {
            ADMINISTRATOR: "VACD",
            DOMAIN_MANAGER: "VACD",
            ANALYST: "VACD",
            APPROVER: "V",
            READER: "V",
            AUDITEE: "V",
        }
        for m in ("referencecontrol", "threat")
    },
    "complianceassessment": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    # R2-4: campaigns create audits, so they follow audits; reviews are read by all,
    # decided by their own reviewer.
    "campaign": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    "complianceassessmentreview": {
        ADMINISTRATOR: "V",
        DOMAIN_MANAGER: "V",
        ANALYST: "V",
        APPROVER: "V",
        READER: "V",
    },
    "riskassessmentreview": {
        ADMINISTRATOR: "V",
        DOMAIN_MANAGER: "V",
        ANALYST: "V",
        APPROVER: "V",
        READER: "V",
    },
    "requirementassessment": {
        ADMINISTRATOR: "VC",
        DOMAIN_MANAGER: "VC",
        ANALYST: "VC",
        APPROVER: "V",
        READER: "V",
    },
    "requirementassignment": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    "appliedcontrol": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    "evidence": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VACD", ANALYST: "VACD", APPROVER: "V", READER: "V"},
    # R2-6: upload links follow the evidence they fill.
    "evidencerequest": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    # R3-2: audit shares follow audits; who may change an audit shares it (VACD), readers see them.
    "auditshare": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    # R3-2: quick forms and what they send follow vendor reviews (third-party work).
    **{
        m: {
            ADMINISTRATOR: "VACD",
            DOMAIN_MANAGER: "VACD",
            ANALYST: "VACD",
            APPROVER: "V",
            READER: "V",
        }
        for m in ("questionnaire", "questionnairerequest", "questionnairefile")
    },
    "evidencerevision": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    "asset": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VACD", ANALYST: "VACD", APPROVER: "V", READER: "V"},
    # Not in the §6.2 table; follows Asset, the object it describes (decision, Phase 3).
    "vulnerability": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    # Release 2 registers (requests 4 and 6): as vulnerabilities and assets.
    **{
        m: {
            ADMINISTRATOR: "VACD",
            DOMAIN_MANAGER: "VACD",
            ANALYST: "VACD",
            APPROVER: "V",
            READER: "V",
        }
        for m in ("patch", "threatindicator", "vendor", "vendorreview", "vendorfinding")
    },
    # R3-6: library drafts are written and published by administrators only.
    "librarydraft": {ADMINISTRATOR: "VACD"},
    # R3-5: custom metrics; their snapshots are read through the metric.
    "metric": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VACD", ANALYST: "VACD", APPROVER: "V", READER: "V"},
    # R3-4: tickets follow the objects they are opened for (controls, findings, incidents).
    "ticket": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    # R3-3: impact analyses and EBIOS RM studies are risk work, granted as risk assessments.
    **{
        m: {
            ADMINISTRATOR: "VACD",
            DOMAIN_MANAGER: "VACD",
            ANALYST: "VACD",
            APPROVER: "V",
            READER: "V",
        }
        for m in (
            "businessimpactanalysis",
            "assetassessment",
            "ebiosstudy",
            "fearedevent",
            "roto",
            "stakeholder",
            "strategicscenario",
            "operationalscenario",
        )
    },
    "riskassessment": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    "riskscenario": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VACD",
        ANALYST: "VACD",
        APPROVER: "V",
        READER: "V",
    },
    "filteringlabel": {
        ADMINISTRATOR: "VACD",
        DOMAIN_MANAGER: "VA",
        ANALYST: "VA",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    # R3-7: the assistant's settings hold the provider API key: administrators only.
    "assistantsettings": {ADMINISTRATOR: "VC"},
    "globalsettings": {
        ADMINISTRATOR: "VC",
        DOMAIN_MANAGER: "V",
        ANALYST: "V",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    "featureflags": {
        ADMINISTRATOR: "VC",
        DOMAIN_MANAGER: "V",
        ANALYST: "V",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    "logentry": {ADMINISTRATOR: "V"},  # django-auditlog, GET /api/audit-log/ admin only
    # Release 2: every form reads its definition; only administrators customise (request 2).
    "formschema": {
        ADMINISTRATOR: "VC",
        DOMAIN_MANAGER: "V",
        ANALYST: "V",
        APPROVER: "V",
        READER: "V",
        AUDITEE: "V",
    },
    # Release 2, request 4: API connections hold credentials; administrators only.
    "connection": {ADMINISTRATOR: "VACD"},
    # R2-1: webhooks hold a signing secret and see every event; administrators only.
    "webhook": {ADMINISTRATOR: "VACD"},
    # R2-2: teams follow user groups (managers keep their own domain's); an invitation lives in the
    # group's folder, so a domain manager invites into their own domain's groups only.
    "team": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VACD", ANALYST: "V", APPROVER: "V", READER: "V"},
    "invitation": {ADMINISTRATOR: "VACD", DOMAIN_MANAGER: "VAD"},
    # R2-3: risk governance follows risk scenarios; the Approver decides (custom permissions below).
    **{
        m: {
            ADMINISTRATOR: "VACD",
            DOMAIN_MANAGER: "VACD",
            ANALYST: "VACD",
            APPROVER: "V",
            READER: "V",
        }
        for m in ("riskacceptance", "securityexception", "incident", "findingsassessment", "finding")
    },
}
# Custom (non-CRUD) permissions per role. They exist once the owning model ships.
CUSTOM: dict[str, tuple[str, ...]] = {
    ADMINISTRATOR: (
        "transition_requirementassignment",
        "backup",
        "restore",
        "approve_riskacceptance",
        "approve_securityexception",
    ),
    # R2-3 (Spec §2): the Approver approves risk acceptances and security exceptions.
    APPROVER: ("approve_riskacceptance", "approve_securityexception"),
    DOMAIN_MANAGER: ("transition_requirementassignment",),
    ANALYST: ("transition_requirementassignment",),
}
_VERBS = {"V": "view", "A": "add", "C": "change", "D": "delete"}


def expected_codenames(role: str) -> set[str]:
    codes = {f"{_VERBS[v]}_{model}" for model, row in MATRIX.items() for v in row.get(role, "")}
    return codes | set(CUSTOM.get(role, ()))


def sync_builtin_roles(**_kwargs: Any) -> None:
    from iam.models import Folder, Role, RoleAssignment, UserGroup

    with transaction.atomic():
        root = Folder.objects.filter(content_type=Folder.ContentType.ROOT).first()
        if root is None:
            return
        for name in BUILTIN_ROLES:
            role, _created = Role.objects.get_or_create(name=name, defaults={"folder": root, "builtin": True})
            if not role.builtin:
                role.builtin = True
                role.save(update_fields=["builtin"])
            wanted = expected_codenames(name)
            role.permissions.set(Permission.objects.filter(codename__in=wanted))
        admin_group, _ = UserGroup.objects.get_or_create(
            name=ADMINISTRATORS_GROUP, folder=root, defaults={"builtin": True}
        )
        if not RoleAssignment.objects.filter(user_group=admin_group, builtin=True).exists():
            ra = RoleAssignment.objects.create(
                user_group=admin_group,
                role=Role.objects.get(name=ADMINISTRATOR),
                folder=root,
                is_recursive=True,
                builtin=True,
            )
            ra.perimeter_folders.set([root])
        from iam.models import User

        for user in User.objects.filter(is_superuser=True):
            user.user_groups.add(admin_group)


def add_to_administrators(user: Any) -> None:
    from iam.models import Folder, UserGroup

    group = UserGroup.objects.filter(name=ADMINISTRATORS_GROUP, folder=Folder.get_root_folder()).first()
    if group is None:
        sync_builtin_roles()
        group = UserGroup.objects.get(name=ADMINISTRATORS_GROUP, folder=Folder.get_root_folder())
    user.user_groups.add(group)


def create_domain_groups(domain: Any) -> None:
    """FR-IAM-06: five builtin groups per domain, each with a recursive assignment."""
    from iam.models import Role, RoleAssignment, UserGroup

    for role_name in DOMAIN_GROUP_ROLES:
        group, created = UserGroup.objects.get_or_create(
            name=f"{domain.name} - {role_name}", folder=domain, defaults={"builtin": True}
        )
        if created:
            ra = RoleAssignment.objects.create(
                user_group=group,
                role=Role.objects.get(name=role_name),
                folder=domain,
                is_recursive=True,
                builtin=True,
            )
            ra.perimeter_folders.set([domain])
