"""Library acceptance, import and unload (Spec §6.4, LG-07).

Every check that can fail returns a list of readable messages, so the UI can show them all at once.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from django.db import transaction
from django.db.models import ProtectedError
from jsonschema import Draft202012Validator, FormatChecker

from iam.models import Folder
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

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
SCHEMA_PATH = Path(__file__).parent / "schema" / "library.schema.json"
DEMO_DIR = Path(__file__).parent / "demo"
# Built from the publishers' files by tools/libraries/build.py; see NOTICE.md for each licence.
BUNDLED_DIR = Path(__file__).parent / "bundled"
REFERENTIAL_MODELS: tuple[type[Any], ...] = (
    Framework,
    RequirementNode,
    ReferenceControl,
    Threat,
    RiskMatrix,
    RequirementMappingSet,
)
_META_FIELDS = (
    "locale",
    "ref_id",
    "name",
    "description",
    "copyright",
    "provider",
    "packager",
    "translations",
)
_COMMON = ("ref_id", "name", "description", "annotation", "provider", "translations")


class LibraryError(Exception):
    """A library was refused. `errors` holds every reason found, for display."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


def _refuse_aliases(text: str) -> None:
    """Aliases let a few kilobytes expand into a huge structure ("billion laughs"); library files never
    need them. yaml.parse only tokenises the stream: it constructs no Python objects."""
    for event in yaml.parse(text, Loader=yaml.SafeLoader):
        if isinstance(event, yaml.AliasEvent):
            raise LibraryError(["YAML aliases (*name) are not allowed in library files."])


@cache
def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


# --- acceptance (UPLOAD_OK) ------------------------------------------------------------------


def parse(raw: bytes) -> tuple[dict[str, Any], str]:
    if len(raw) > MAX_UPLOAD_BYTES:
        raise LibraryError(["The file is larger than 10 MB."])
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LibraryError(["The file is not UTF-8 text."]) from exc
    try:
        _refuse_aliases(text)
        doc = yaml.safe_load(text)  # FR-LIB-01: safe_load only
    except yaml.YAMLError as exc:
        problem = getattr(exc, "problem", None) or str(exc).splitlines()[0]
        raise LibraryError([f"The file could not be read as YAML or JSON: {problem}."]) from exc
    if not isinstance(doc, dict):
        raise LibraryError(["The file must contain one library object at the top level."])
    return doc, text


def _path(error: Any) -> str:
    return "/".join(str(p) for p in error.absolute_path) or "(top level)"


def _schema_message(error: Any) -> str:
    if error.validator == "additionalProperties":
        extra = sorted(set(error.instance) - set(error.schema.get("properties", {})))
        return f"{_path(error)}: unknown key(s) {', '.join(extra)}"
    if (
        error.validator == "pattern"
        and isinstance(error.instance, str)
        and "urn" in error.schema.get("pattern", "")
    ):
        return f"{_path(error)}: '{error.instance}' is not a valid lowercase URN of the expected type"
    return f"{_path(error)}: {error.message}"


def matrix_errors(matrix: dict[str, Any]) -> list[str]:
    """MATRIX_GRID_OK (LG-07, §7.8)."""
    name = matrix.get("urn", "risk matrix")
    errors: list[str] = []
    for scale in ("probability", "impact", "risk"):
        ids = [item["id"] for item in matrix[scale]]
        if ids != list(range(len(ids))):
            errors.append(f"{name}: {scale} ids must be 0, 1, 2… in order")
    grid, risk_ids = matrix["grid"], {r["id"] for r in matrix["risk"]}
    if len(grid) != len(matrix["probability"]):
        rows, wanted = len(grid), len(matrix["probability"])
        errors.append(f"{name}: the grid has {rows} rows; it needs one per probability ({wanted})")
    for row_no, row in enumerate(grid):
        if len(row) != len(matrix["impact"]):
            cells, wanted = len(row), len(matrix["impact"])
            errors.append(f"{name}: grid row {row_no} has {cells} cells; it needs one per impact ({wanted})")
        bad = sorted({v for v in row if v not in risk_ids})
        if bad:
            errors.append(f"{name}: grid row {row_no} uses unknown risk id(s) {bad}")
    return errors


def validate(doc: dict[str, Any]) -> list[str]:
    errors = [
        _schema_message(e) for e in sorted(_validator().iter_errors(doc), key=lambda e: list(e.absolute_path))
    ]
    if errors:
        return errors  # the checks below rely on the shape
    objects = doc["objects"]
    urns = [doc["urn"]]
    for key in ("reference_controls", "threats", "risk_matrix", "requirement_mapping_sets"):
        urns += [o["urn"] for o in objects.get(key, [])]
    framework = objects.get("framework")
    nodes = framework["requirement_nodes"] if framework else []
    if framework:
        urns += [framework["urn"]] + [n["urn"] for n in nodes]
    errors += [f"URN used more than once: {urn}" for urn, n in sorted(Counter(urns).items()) if n > 1]
    seen: set[str] = set()
    groups = {g["ref_id"] for g in (framework or {}).get("implementation_groups_definition") or []}
    for node in nodes:
        parent = node.get("parent_urn")
        if parent and parent not in seen:
            errors.append(f"{node['urn']}: parent_urn {parent} must be a requirement node listed before it")
        seen.add(node["urn"])
        unknown = sorted(set(node.get("implementation_groups") or []) - groups)
        if unknown:
            errors.append(f"{node['urn']}: unknown implementation group(s) {', '.join(unknown)}")
    if framework and framework.get("min_score", 0) > framework.get("max_score", 100):
        errors.append(f"{framework['urn']}: min_score is above max_score")
    for matrix in objects.get("risk_matrix", []):
        errors += matrix_errors(matrix)
    return errors


def objects_meta(doc: dict[str, Any]) -> dict[str, int]:
    objects = doc["objects"]
    framework = objects.get("framework")
    counts = {
        "frameworks": 1 if framework else 0,
        "requirement_nodes": len(framework["requirement_nodes"]) if framework else 0,
        "requirements": sum(1 for n in framework["requirement_nodes"] if n["assessable"]) if framework else 0,
        "reference_controls": len(objects.get("reference_controls", [])),
        "threats": len(objects.get("threats", [])),
        "risk_matrices": len(objects.get("risk_matrix", [])),
        "requirement_mapping_sets": len(objects.get("requirement_mapping_sets", [])),
    }
    return {k: v for k, v in counts.items() if v}


def store(raw: bytes, *, builtin: bool = False) -> StoredLibrary:
    """UPLOAD_OK, then save as a StoredLibrary in root. Nothing is saved on any error."""
    doc, text = parse(raw)
    errors = validate(doc)
    if errors:
        raise LibraryError(errors)
    urn, version = doc["urn"], doc["version"]
    if StoredLibrary.objects.filter(urn=urn, version=version).exists():
        raise LibraryError([f"Version {version} of {urn} is already stored."])
    newer = StoredLibrary.objects.filter(urn=urn, version__gt=version).order_by("-version").first()
    if newer is not None:
        raise LibraryError([f"A newer version ({newer.version}) of {urn} is already stored."])
    return StoredLibrary.objects.create(
        folder=Folder.get_root_folder(),
        urn=urn,
        version=version,
        publication_date=doc.get("publication_date"),
        dependencies=doc.get("dependencies", []),
        objects_meta=objects_meta(doc),
        content=text,
        hash_checksum=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        builtin=builtin,
        **{f: doc.get(f, "" if f != "translations" else {}) for f in _META_FIELDS},
    )


def bundled_files() -> list[Path]:
    """The synthetic demo library, then the frameworks whose licence allows redistribution (§2.5)."""
    return sorted(DEMO_DIR.glob("*.yaml")) + sorted(BUNDLED_DIR.glob("*.yaml"))


def register_bundled() -> list[StoredLibrary]:
    """The libraries shipped with the product are known to every instance, as builtin (FR-LIB-11)."""
    stored = []
    for path in bundled_files():
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig")
        # Runs after every migrate: skip the parse (seconds for SP 800-53) when nothing changed.
        if StoredLibrary.objects.filter(
            hash_checksum=hashlib.sha256(text.encode("utf-8")).hexdigest()
        ).exists():
            continue
        doc, _ = parse(raw)
        if not StoredLibrary.objects.filter(urn=doc["urn"], version__gte=doc["version"]).exists():
            stored.append(store(raw, builtin=True))
    return stored


# --- import (IMPORT_OK) ----------------------------------------------------------------------


def _questions(data: dict[str, Any]) -> list[dict[str, Any]] | None:
    """R2-4: a requirement's questions, checked like an audit's own (core.questions)."""
    from core.questions import QuestionError, validate_questions

    try:
        return validate_questions(data.get("questions")) or None
    except QuestionError as exc:
        raise LibraryError([f"{data.get('urn')}: {m}" for m in exc.messages]) from exc


def _common(data: dict[str, Any]) -> dict[str, Any]:
    return {f: data.get(f, {} if f == "translations" else "") for f in _COMMON}


@transaction.atomic
def import_library(stored: StoredLibrary, _chain: tuple[str, ...] = ()) -> LoadedLibrary:
    """Dependencies first, then every object, in one transaction: any failure leaves nothing behind."""
    if LoadedLibrary.objects.filter(urn=stored.urn).exists():
        raise LibraryError([f"{stored.urn} is already loaded: update it to this version instead."])
    if stored.urn in _chain:
        raise LibraryError([f"Dependency cycle: {' → '.join((*_chain, stored.urn))}"])

    dependencies: list[LoadedLibrary] = []
    missing: list[str] = []
    for dep_urn in stored.dependencies:
        loaded = LoadedLibrary.objects.filter(urn=dep_urn).first()
        if loaded is None:
            candidate = StoredLibrary.objects.filter(urn=dep_urn).order_by("-version").first()
            if candidate is None:
                missing.append(dep_urn)
                continue
            loaded = import_library(candidate, (*_chain, stored.urn))
        dependencies.append(loaded)
    if missing:
        raise LibraryError([f"Missing dependency: {urn}" for urn in missing])

    doc, _ = parse(stored.content.encode("utf-8"))
    errors = validate(doc)
    if errors:
        raise LibraryError(errors)
    objects = doc["objects"]
    framework_data = objects.get("framework")
    nodes_data = framework_data["requirement_nodes"] if framework_data else []
    all_urns = [
        o["urn"]
        for k in ("reference_controls", "threats", "risk_matrix", "requirement_mapping_sets")
        for o in objects.get(k, [])
    ]
    if framework_data:
        all_urns += [framework_data["urn"], *(n["urn"] for n in nodes_data)]
    taken = sorted(
        u
        for model in REFERENTIAL_MODELS
        for u in model.objects.filter(urn__in=all_urns).values_list("urn", flat=True)
    )
    if taken:
        raise LibraryError([f"An object with this URN already exists: {urn}" for urn in taken])

    root = Folder.get_root_folder()
    library = LoadedLibrary.objects.create(
        folder=root,
        urn=stored.urn,
        version=stored.version,
        publication_date=stored.publication_date,
        objects_meta=stored.objects_meta,
        **{f: getattr(stored, f) for f in _META_FIELDS},
    )
    library.dependencies.set(dependencies)
    owned = {"folder": root, "library": library, "is_published": True}

    controls = {
        str(rc.urn): rc
        for rc in ReferenceControl.objects.bulk_create(
            ReferenceControl(
                urn=d["urn"],
                category=d.get("category", ""),
                csf_function=d.get("csf_function", ""),
                typical_evidence=d.get("typical_evidence", ""),
                **_common(d),
                **owned,
            )
            for d in objects.get("reference_controls", [])
        )
    }
    threats = {
        str(t.urn): t
        for t in Threat.objects.bulk_create(
            Threat(urn=d["urn"], **_common(d), **owned) for d in objects.get("threats", [])
        )
    }
    for d in objects.get("risk_matrix", []):
        definition = {k: d[k] for k in ("probability", "impact", "risk", "grid")}
        RiskMatrix.objects.create(urn=d["urn"], json_definition=definition, **_common(d), **owned)

    if framework_data:
        _import_framework(framework_data, controls, threats, dependencies, owned)
    for d in objects.get("requirement_mapping_sets", []):
        RequirementMappingSet.objects.create(
            **mapping_fields(d, library, dependencies), **_common(d), **owned
        )

    stored.is_loaded = True
    stored.save(update_fields=["is_loaded", "updated_at"])
    return library


def mapping_fields(
    data: dict[str, Any], library: LoadedLibrary, dependencies: list[LoadedLibrary]
) -> dict[str, Any]:
    """R2-5: a mapping set's frameworks (this library's or a loaded dependency's) and checked rules."""
    allowed = [library, *dependencies]
    frameworks = {
        str(f.urn): f
        for f in Framework.objects.filter(
            urn__in=[data["source_framework_urn"], data["target_framework_urn"]], library__in=allowed
        )
    }
    errors = [
        f"{data['urn']}: unknown framework {u} (load its library as a dependency)"
        for u in (data["source_framework_urn"], data["target_framework_urn"])
        if u not in frameworks
    ]
    if errors:
        raise LibraryError(errors)
    source, target = frameworks[data["source_framework_urn"]], frameworks[data["target_framework_urn"]]
    src = set(RequirementNode.objects.filter(framework=source).values_list("urn", flat=True))
    tgt = set(RequirementNode.objects.filter(framework=target).values_list("urn", flat=True))
    rules = data["mapping_rules"]
    unknown = sorted(
        {r["source_requirement_urn"] for r in rules} - src
        | {r["target_requirement_urn"] for r in rules} - tgt
    )
    if unknown:
        raise LibraryError([f"{data['urn']}: unknown requirement {u}" for u in unknown[:20]])
    return {
        "urn": data["urn"],
        "source_framework": source,
        "target_framework": target,
        "mapping_rules": [
            {
                "source_requirement_urn": r["source_requirement_urn"],
                "target_requirement_urn": r["target_requirement_urn"],
                "relationship": r["relationship"],
                "rationale": r.get("rationale", ""),
                "strength_of_relationship": r.get("strength_of_relationship"),
            }
            for r in rules
        ],
    }


def _import_framework(
    data: dict[str, Any],
    controls: dict[str, ReferenceControl],
    threats: dict[str, Threat],
    dependencies: list[LoadedLibrary],
    owned: dict[str, Any],
) -> Framework:
    framework = Framework.objects.create(
        urn=data["urn"],
        min_score=data.get("min_score", 0),
        max_score=data.get("max_score", 100),
        scores_definition=data.get("scores_definition"),
        implementation_groups_definition=data.get("implementation_groups_definition"),
        **_common(data),
        **owned,
    )
    nodes_data = data["requirement_nodes"]
    # Links may point at objects of this library or of a loaded dependency, never anything else.
    wanted_rc = {u for n in nodes_data for u in n.get("reference_controls", [])} - set(controls)
    wanted_th = {u for n in nodes_data for u in n.get("threats", [])} - set(threats)
    if wanted_rc:
        found = ReferenceControl.objects.filter(urn__in=wanted_rc, library__in=dependencies)
        controls |= {str(rc.urn): rc for rc in found}
    if wanted_th:
        threats |= {str(t.urn): t for t in Threat.objects.filter(urn__in=wanted_th, library__in=dependencies)}
    unknown = sorted((wanted_rc - set(controls)) | (wanted_th - set(threats)))
    if unknown:
        raise LibraryError([f"Requirement links to an unknown object: {urn}" for urn in unknown])

    depth_of: dict[str, int] = {}
    nodes = []
    for order, d in enumerate(nodes_data):  # file order is kept within every set of siblings
        parent = d.get("parent_urn")
        depth = d.get("depth") or (depth_of[parent] + 1 if parent else 1)
        depth_of[d["urn"]] = depth
        nodes.append(
            RequirementNode(
                framework=framework,
                urn=d["urn"],
                parent_urn=parent or "",
                order_id=order,
                assessable=d["assessable"],
                depth=depth,
                implementation_groups=d.get("implementation_groups"),
                weight=d.get("weight", 1),
                importance=d.get("importance", RequirementNode.Importance.UNDEFINED),
                typical_evidence=d.get("typical_evidence", ""),
                questions=_questions(d),
                **_common(d),
                **owned,
            )
        )
    RequirementNode.objects.bulk_create(nodes)
    rc_links = RequirementNode.reference_controls.through
    th_links = RequirementNode.threats.through
    rc_links.objects.bulk_create(
        rc_links(requirementnode=node, referencecontrol=controls[u])
        for node, d in zip(nodes, nodes_data, strict=True)
        for u in d.get("reference_controls", [])
    )
    th_links.objects.bulk_create(
        th_links(requirementnode=node, threat=threats[u])
        for node, d in zip(nodes, nodes_data, strict=True)
        for u in d.get("threats", [])
    )
    return framework


# --- unload (UNLOAD_OK) ----------------------------------------------------------------------


def unload_blockers(library: LoadedLibrary) -> list[str]:
    return [f"Library {dep.name} depends on it" for dep in library.dependents.order_by("name")]


def unload(library: LoadedLibrary) -> None:
    """Deletes the library and everything it created, unless something still uses it (FR-LIB-05)."""
    blockers = unload_blockers(library)
    if blockers:
        raise LibraryError(blockers)
    try:
        with transaction.atomic():
            StoredLibrary.objects.filter(urn=library.urn, version=library.version).update(is_loaded=False)
            library.delete()
    except ProtectedError as exc:
        users = sorted({f"{_label(o)} uses it" for o in exc.protected_objects})
        raise LibraryError(users) from exc


def _label(obj: Any) -> str:
    return f"{str(obj._meta.verbose_name).capitalize()} “{obj}”"
