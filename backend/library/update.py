"""Updating a loaded library to a newer stored version (R2-5).

`plan()` is the preview and `apply()` carries it out. Apply works the plan out again inside its
transaction, so the preview and the outcome are the same function of the same data.

Objects are matched by URN:

- **Added** objects are created.
- **Changed** objects are updated in place, keeping every link to them.
- **Removed** objects are deleted, unless something uses them. Then they are kept and marked
  unpublished (`is_published = False`).

For every audit on the framework:

- each new requirement gets an assessment, not assessed, selected by the audit's groups;
- the assessments of a removed requirement are archived (out of scope, kept as they were);
- every other assessment is left exactly as it was, result included.

A risk matrix in use cannot be removed or have its grid changed: that would change risk levels
already rated.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction

from core.compliance import is_selected
from core.models import AppliedControl, ComplianceAssessment, RequirementAssessment, RiskAssessment
from library import services
from library.models import (
    Framework,
    LoadedLibrary,
    ReferenceControl,
    RequirementMappingSet,
    RequirementNode,
    RiskMatrix,
    StoredLibrary,
    Threat,
)

COMMON = services._COMMON
NODE_FIELDS = (
    "parent_urn",
    "order_id",
    "assessable",
    "depth",
    "implementation_groups",
    "weight",
    "importance",
    "typical_evidence",
    "questions",
)


def _node_values(nodes_data: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    depth_of: dict[str, int] = {}
    out: dict[str, dict[str, Any]] = {}
    for order, d in enumerate(nodes_data):
        parent = d.get("parent_urn")
        depth = d.get("depth") or (depth_of[parent] + 1 if parent else 1)
        depth_of[d["urn"]] = depth
        out[d["urn"]] = {
            "parent_urn": parent or "",
            "order_id": order,
            "assessable": d["assessable"],
            "depth": depth,
            "implementation_groups": d.get("implementation_groups"),
            "weight": d.get("weight", 1),
            "importance": d.get("importance", RequirementNode.Importance.UNDEFINED),
            "typical_evidence": d.get("typical_evidence", ""),
            "questions": services._questions(d),
            **services._common(d),
            "_links": (tuple(d.get("reference_controls", [])), tuple(d.get("threats", []))),
        }
    return out


def _differs(obj: Any, values: dict[str, Any]) -> bool:
    # A shift in position alone (another requirement added or removed) is not a change to show.
    return any(getattr(obj, k) != v for k, v in values.items() if not k.startswith("_") and k != "order_id")


def _diff(current: dict[str, Any], new: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    return {
        "added": [u for u in new if u not in current or not current[u].is_published],
        "changed": [
            u for u in new if u in current and current[u].is_published and _differs(current[u], new[u])
        ],
        "removed": [u for u, o in current.items() if u not in new and o.is_published],
    }


def _simple(objects: list[dict[str, Any]], fields_of: Any) -> dict[str, dict[str, Any]]:
    return {d["urn"]: {**services._common(d), **fields_of(d)} for d in objects}


def _rc_extra(d: dict[str, Any]) -> dict[str, Any]:
    return {
        "category": d.get("category", ""),
        "csf_function": d.get("csf_function", ""),
        "typical_evidence": d.get("typical_evidence", ""),
    }


def _matrix_extra(d: dict[str, Any]) -> dict[str, Any]:
    return {"json_definition": {k: d[k] for k in ("probability", "impact", "risk", "grid")}}


class _Plan:
    """Everything the update would do, computed once; `summary()` is the preview's body."""

    def __init__(self, loaded: LoadedLibrary, stored: StoredLibrary) -> None:
        self.loaded, self.stored = loaded, stored
        self.blockers: list[str] = []
        if stored.urn != loaded.urn:
            raise services.LibraryError(["This stored library is not a version of the loaded one."])
        if stored.version <= loaded.version:
            raise services.LibraryError([f"Version {stored.version} is not newer than {loaded.version}."])
        doc, _ = services.parse(stored.content.encode("utf-8"))
        errors = services.validate(doc)
        if errors:
            raise services.LibraryError(errors)
        self.doc = doc
        objects = doc["objects"]
        self.deps: list[LoadedLibrary] = []
        for urn in doc.get("dependencies", []):
            dep = LoadedLibrary.objects.filter(urn=urn).first()
            if dep is None:
                self.blockers.append(f"Load the library {urn} first: the new version depends on it.")
            else:
                self.deps.append(dep)

        own = {"library": loaded}
        self.rc_now = {str(o.urn): o for o in ReferenceControl.objects.filter(**own)}
        self.th_now = {str(o.urn): o for o in Threat.objects.filter(**own)}
        self.mx_now = {str(o.urn): o for o in RiskMatrix.objects.filter(**own)}
        self.ms_now = {str(o.urn): o for o in RequirementMappingSet.objects.filter(**own)}
        self.rc_new = _simple(objects.get("reference_controls", []), _rc_extra)
        self.th_new = _simple(objects.get("threats", []), lambda d: {})
        self.mx_new = _simple(objects.get("risk_matrix", []), _matrix_extra)
        self.ms_data = {d["urn"]: d for d in objects.get("requirement_mapping_sets", [])}

        self.framework = Framework.objects.filter(**own).first()
        fw = objects.get("framework")
        self.fw_data = fw
        if self.framework is not None and (fw is None or fw["urn"] != self.framework.urn):
            self.blockers.append("The new version does not carry the same framework; it cannot replace it.")
        self.nodes_now = (
            {str(n.urn): n for n in RequirementNode.objects.filter(framework=self.framework)}
            if self.framework
            else {}
        )
        self.nodes_new = _node_values(fw["requirement_nodes"]) if fw else {}

        mine = set(self.rc_now) | set(self.th_now) | set(self.mx_now) | set(self.ms_now) | set(self.nodes_now)
        if self.framework:
            mine.add(str(self.framework.urn))
        wanted = (
            set(self.rc_new) | set(self.th_new) | set(self.mx_new) | set(self.ms_data) | set(self.nodes_new)
        )
        if fw:
            wanted.add(fw["urn"])
        taken = sorted(
            u
            for model in services.REFERENTIAL_MODELS
            for u in model.objects.filter(urn__in=wanted - mine).values_list("urn", flat=True)
        )
        self.blockers += [f"An object of another library already has this URN: {u}" for u in taken]

        self.rc = _diff(self.rc_now, self.rc_new)
        self.th = _diff(self.th_now, self.th_new)
        self.mx = _diff(self.mx_now, self.mx_new)
        self.nodes = _diff(self.nodes_now, self.nodes_new)
        for urn in self.mx["removed"] + self.mx["changed"]:
            matrix = self.mx_now[urn]
            if RiskAssessment.objects.filter(risk_matrix=matrix).exists() and (
                urn in self.mx["removed"] or matrix.json_definition != self.mx_new[urn]["json_definition"]
            ):
                self.blockers.append(
                    f"The risk matrix {matrix.name} is used by risk assessments and would change."
                )

        self.audits = (
            list(ComplianceAssessment.objects.filter(framework=self.framework).order_by("name"))
            if self.framework
            else []
        )

    def summary(self) -> dict[str, Any]:
        def nodes(urns: list[str], source: str) -> list[dict[str, str]]:
            out = []
            for u in urns:
                if source == "new":
                    v = self.nodes_new[u]
                    out.append({"urn": u, "ref_id": v["ref_id"], "name": v["name"]})
                else:
                    n = self.nodes_now[u]
                    out.append({"urn": u, "ref_id": n.ref_id, "name": n.name})
            return out

        removed = [self.nodes_now[u] for u in self.nodes["removed"]]
        added_count = len(self.nodes["added"])
        audits = []
        for audit in self.audits:
            archived = RequirementAssessment.objects.filter(
                compliance_assessment=audit, requirement__in=removed, archived=False
            ).count()
            total = RequirementAssessment.objects.filter(compliance_assessment=audit, archived=False).count()
            audits.append(
                {
                    "id": str(audit.pk),
                    "name": audit.name,
                    "added": added_count,
                    "archived": archived,
                    "kept": total - archived,
                }
            )
        return {
            "from_version": self.loaded.version,
            "to_version": self.stored.version,
            "requirements": {
                "added": nodes(self.nodes["added"], "new"),
                "changed": nodes(self.nodes["changed"], "new"),
                "removed": nodes(self.nodes["removed"], "now"),
            },
            "reference_controls": {k: len(v) for k, v in self.rc.items()},
            "threats": {k: len(v) for k, v in self.th.items()},
            "risk_matrices": {k: len(v) for k, v in self.mx.items()},
            "audits": audits,
            "blockers": self.blockers,
        }


def plan(loaded: LoadedLibrary, stored: StoredLibrary) -> dict[str, Any]:
    return _Plan(loaded, stored).summary()


def _upsert(
    model: Any, now: dict[str, Any], new: dict[str, dict[str, Any]], owned: dict[str, Any]
) -> dict[str, Any]:
    out = {}
    for urn, values in new.items():
        obj = now.get(urn)
        if obj is None:
            obj = model.objects.create(urn=urn, **values, **owned)
        else:
            for k, v in values.items():
                setattr(obj, k, v)
            obj.is_published = True
            obj.save()
        out[urn] = obj
    return out


def _retire(objs: list[Any], used: Any) -> None:
    for obj in objs:
        if used(obj):
            obj.is_published = False
            obj.save(update_fields=["is_published", "updated_at"])
        else:
            obj.delete()


@transaction.atomic
def apply(loaded: LoadedLibrary, stored: StoredLibrary) -> dict[str, Any]:
    p = _Plan(loaded, stored)
    summary = p.summary()
    if p.blockers:
        raise services.LibraryError(p.blockers)
    doc = p.doc
    for f in services._META_FIELDS:
        setattr(loaded, f, doc.get(f, "" if f != "translations" else {}))
    loaded.version = stored.version
    loaded.publication_date = stored.publication_date
    loaded.objects_meta = stored.objects_meta
    loaded.save()
    loaded.dependencies.set(p.deps)
    owned = {"folder": loaded.folder, "library": loaded}

    controls = _upsert(ReferenceControl, p.rc_now, p.rc_new, owned)
    threats = _upsert(Threat, p.th_now, p.th_new, owned)
    _upsert(RiskMatrix, p.mx_now, p.mx_new, owned)
    _retire(
        [p.rc_now[u] for u in p.rc["removed"]],
        lambda o: (
            AppliedControl.objects.filter(reference_control=o).exists()
            or o.requirement_nodes.exclude(framework=p.framework).exists()
        ),
    )
    _retire(
        [p.th_now[u] for u in p.th["removed"]],
        lambda o: (
            o.risk_scenarios.exists()
            or o.incidents.exists()
            or o.indicators.exists()
            or o.requirement_nodes.exclude(framework=p.framework).exists()
        ),
    )
    _retire([p.mx_now[u] for u in p.mx["removed"]], lambda o: False)

    if p.framework is not None and p.fw_data is not None:
        _update_framework(p, p.framework, p.fw_data, controls, threats)
    elif p.fw_data is not None:
        services._import_framework(p.fw_data, controls, threats, p.deps, {**owned, "is_published": True})

    for urn, d in p.ms_data.items():
        fields = services.mapping_fields(d, loaded, p.deps)
        obj = p.ms_now.get(urn)
        if obj is None:
            RequirementMappingSet.objects.create(**fields, **services._common(d), **owned)
        else:
            for k, v in {**fields, **services._common(d)}.items():
                setattr(obj, k, v)
            obj.is_published = True
            obj.save()
    for urn, obj in p.ms_now.items():
        if urn not in p.ms_data:
            obj.delete()

    StoredLibrary.objects.filter(urn=loaded.urn).exclude(pk=stored.pk).update(is_loaded=False)
    stored.is_loaded = True
    stored.save(update_fields=["is_loaded", "updated_at"])
    return summary


def _update_framework(
    p: _Plan, framework: Framework, fw: dict[str, Any], controls: dict[str, Any], threats: dict[str, Any]
) -> None:
    for k, v in {
        **services._common(fw),
        "min_score": fw.get("min_score", 0),
        "max_score": fw.get("max_score", 100),
        "scores_definition": fw.get("scores_definition"),
        "implementation_groups_definition": fw.get("implementation_groups_definition"),
    }.items():
        setattr(framework, k, v)
    framework.save()

    # Links may also point at a dependency's objects.
    extra_rc = {str(o.urn): o for o in ReferenceControl.objects.filter(library__in=p.deps)}
    extra_th = {str(o.urn): o for o in Threat.objects.filter(library__in=p.deps)}
    all_rc, all_th = {**extra_rc, **controls}, {**extra_th, **threats}
    fresh: list[RequirementNode] = []
    for urn, values in p.nodes_new.items():
        links = values["_links"]
        fields = {k: v for k, v in values.items() if not k.startswith("_")}
        node = p.nodes_now.get(urn)
        revived = node is not None and not node.is_published
        if node is None:
            node = RequirementNode.objects.create(
                framework=framework, urn=urn, folder=framework.folder, library=framework.library, **fields
            )
            fresh.append(node)
        else:
            for k, v in fields.items():
                setattr(node, k, v)
            node.is_published = True
            node.save()
            if revived:
                RequirementAssessment.objects.filter(requirement=node).update(archived=False)
                fresh.append(node)  # reselect it below; its old assessment is kept
        unknown = [u for u in links[0] if u not in all_rc] + [u for u in links[1] if u not in all_th]
        if unknown:
            raise services.LibraryError([f"Requirement links to an unknown object: {u}" for u in unknown])
        node.reference_controls.set([all_rc[u] for u in links[0]])
        node.threats.set([all_th[u] for u in links[1]])

    removed = [p.nodes_now[u] for u in p.nodes["removed"]]
    for node in removed:
        if RequirementAssessment.objects.filter(requirement=node).exists():
            node.is_published = False
            node.save(update_fields=["is_published", "updated_at"])
            RequirementAssessment.objects.filter(requirement=node).update(archived=True, selected=False)
        else:
            node.delete()

    for audit in p.audits:
        have = set(
            RequirementAssessment.objects.filter(
                compliance_assessment=audit, requirement__in=fresh
            ).values_list("requirement_id", flat=True)
        )
        RequirementAssessment.objects.bulk_create(
            RequirementAssessment(
                compliance_assessment=audit,
                requirement=node,
                folder_id=audit.folder_id,
                selected=is_selected(node.implementation_groups, audit.selected_implementation_groups),
            )
            for node in fresh
            if node.pk not in have
        )
        for ra in RequirementAssessment.objects.filter(
            compliance_assessment=audit, requirement__in=fresh, archived=False
        ).select_related("requirement"):
            wanted = is_selected(ra.requirement.implementation_groups, audit.selected_implementation_groups)
            if ra.selected != wanted:
                ra.selected = wanted
                ra.save(update_fields=["selected"])
