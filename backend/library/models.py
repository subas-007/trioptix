"""Libraries and referential objects (Spec §6.4).

A StoredLibrary is a library file the instance knows; importing it creates a LoadedLibrary and the
referential objects (frameworks, requirement nodes, reference controls, threats, risk matrices),
each pointing back at the LoadedLibrary that created it. `library=None` marks a local object.
"""

from __future__ import annotations

from typing import ClassVar

from django.core.validators import MinValueValidator
from django.db import models

from core.base_models import AbstractBaseModel, FolderMixin


class LibraryMetaMixin(models.Model):
    urn = models.CharField(max_length=255)
    locale = models.CharField(max_length=10, default="en")
    ref_id = models.CharField(max_length=100, blank=True, default="")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    copyright = models.TextField(blank=True, default="")
    version = models.PositiveIntegerField()
    publication_date = models.DateField(null=True, blank=True)
    provider = models.CharField(max_length=200, blank=True, default="")
    packager = models.CharField(max_length=200, blank=True, default="")
    translations = models.JSONField(default=dict, blank=True)
    objects_meta = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.name


class StoredLibrary(AbstractBaseModel, FolderMixin, LibraryMetaMixin):
    dependencies = models.JSONField(default=list, blank=True)
    content = models.TextField()
    hash_checksum = models.CharField(max_length=64)
    is_loaded = models.BooleanField(default=False)
    builtin = models.BooleanField(default=False)

    class Meta:
        ordering: ClassVar = ["name", "-version"]
        verbose_name_plural = "stored libraries"
        constraints: ClassVar = [
            models.UniqueConstraint(fields=["urn", "version"], name="library_storedlibrary_urn_version")
        ]


class LoadedLibrary(AbstractBaseModel, FolderMixin, LibraryMetaMixin):
    dependencies = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="dependents")

    class Meta:
        ordering: ClassVar = ["name"]
        verbose_name_plural = "loaded libraries"
        constraints: ClassVar = [models.UniqueConstraint(fields=["urn"], name="library_loadedlibrary_urn")]


class ReferentialObjectMixin(AbstractBaseModel, FolderMixin):
    # Unique when set; Postgres allows any number of NULLs, which is what local objects have.
    urn = models.CharField(max_length=255, null=True, blank=True, unique=True)
    ref_id = models.CharField(max_length=100, blank=True, default="")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    annotation = models.TextField(blank=True, default="")
    provider = models.CharField(max_length=200, blank=True, default="")
    translations = models.JSONField(default=dict, blank=True)
    # Unloading a library deletes what it created (FR-LIB-05 checks for blockers first).
    library = models.ForeignKey(
        LoadedLibrary, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    is_published = models.BooleanField(default=True)

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return f"{self.ref_id} - {self.name}" if self.ref_id else self.name


class Framework(ReferentialObjectMixin):
    min_score = models.IntegerField(default=0)
    max_score = models.IntegerField(default=100)
    scores_definition = models.JSONField(null=True, blank=True)
    implementation_groups_definition = models.JSONField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["name"]


class ReferenceControl(ReferentialObjectMixin):
    class Category(models.TextChoices):
        POLICY = "policy", "Policy"
        PROCESS = "process", "Process"
        TECHNICAL = "technical", "Technical"
        PHYSICAL = "physical", "Physical"
        PROCEDURE = "procedure", "Procedure"

    class CsfFunction(models.TextChoices):
        GOVERN = "govern", "Govern"
        IDENTIFY = "identify", "Identify"
        PROTECT = "protect", "Protect"
        DETECT = "detect", "Detect"
        RESPOND = "respond", "Respond"
        RECOVER = "recover", "Recover"

    category = models.CharField(max_length=20, choices=Category.choices, blank=True, default="")
    csf_function = models.CharField(max_length=20, choices=CsfFunction.choices, blank=True, default="")
    typical_evidence = models.TextField(blank=True, default="")

    class Meta:
        ordering: ClassVar = ["ref_id", "name"]


class Threat(ReferentialObjectMixin):
    class Meta:
        ordering: ClassVar = ["ref_id", "name"]


class RequirementNode(ReferentialObjectMixin):
    class Importance(models.TextChoices):
        MANDATORY = "mandatory", "Mandatory"
        RECOMMENDED = "recommended", "Recommended"
        NICE_TO_HAVE = "nice_to_have", "Nice to have"
        UNDEFINED = "undefined", "Undefined"

    framework = models.ForeignKey(Framework, on_delete=models.CASCADE, related_name="requirement_nodes")
    parent_urn = models.CharField(max_length=255, blank=True, default="")
    order_id = models.PositiveIntegerField(default=0)
    assessable = models.BooleanField(default=False)
    depth = models.PositiveIntegerField(default=1)
    implementation_groups = models.JSONField(null=True, blank=True)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    importance = models.CharField(max_length=20, choices=Importance.choices, default=Importance.UNDEFINED)
    typical_evidence = models.TextField(blank=True, default="")
    questions = models.JSONField(null=True, blank=True)  # R2 shape, kept now (§6.9)
    reference_controls = models.ManyToManyField(
        ReferenceControl, blank=True, related_name="requirement_nodes"
    )
    threats = models.ManyToManyField(Threat, blank=True, related_name="requirement_nodes")

    class Meta:
        ordering: ClassVar = ["framework", "order_id"]


class RequirementMappingSet(ReferentialObjectMixin):
    """R2-5 (Spec §6.9): how one framework's requirements relate to another's.

    Each rule is `{source_requirement_urn, target_requirement_urn, relationship, rationale,
    strength_of_relationship}`. `relationship` is one of RELATIONSHIPS, read as "the source is
    a … of the target".
    """

    RELATIONSHIPS: ClassVar[tuple[str, ...]] = ("equal", "superset", "subset", "intersect", "not_related")

    source_framework = models.ForeignKey(Framework, on_delete=models.CASCADE, related_name="mappings_out")
    target_framework = models.ForeignKey(Framework, on_delete=models.CASCADE, related_name="mappings_in")
    mapping_rules = models.JSONField(default=list, blank=True)

    class Meta:
        ordering: ClassVar = ["name"]


class RiskMatrix(ReferentialObjectMixin):
    json_definition = models.JSONField()
    is_enabled = models.BooleanField(default=True)

    class Meta:
        ordering: ClassVar = ["name"]
        verbose_name_plural = "risk matrices"


class LibraryDraft(AbstractBaseModel, FolderMixin):
    """R3-6: a library being written in the app. `content` is the library document itself (the
    structure of an uploaded YAML file); publishing stores it as the next version of its URN."""

    name = models.CharField(max_length=255)
    content = models.JSONField(default=dict)
    #: The stored library it was copied from, if any.
    based_on = models.ForeignKey(
        StoredLibrary, null=True, blank=True, on_delete=models.SET_NULL, related_name="drafts"
    )
    #: The stored libraries it became, newest last.
    published = models.ManyToManyField(StoredLibrary, blank=True, related_name="published_from")
    created_by = models.ForeignKey(
        "iam.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering: ClassVar = ["name"]

    def __str__(self) -> str:
        return self.name
