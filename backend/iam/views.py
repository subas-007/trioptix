"""IAM resources (Spec §9.2): folders, users, groups, roles, role assignments, permissions, PATs."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, ClassVar

from django.contrib.auth import password_validation
from django.contrib.auth.models import Permission
from django.db import transaction
from drf_spectacular.utils import extend_schema, inline_serializer
from knox.models import AuthToken
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import UUID_REGEX, BaseModelSerializer, BaseModelViewSet, ScopedRelatedField, request_user
from iam import rbac
from iam.models import Folder, PersonalAccessToken, Role, RoleAssignment, Team, User, UserGroup

MANAGED_APPS = ("iam", "core", "global_settings", "library", "auditlog")


def managed_permissions() -> Any:
    return Permission.objects.filter(content_type__app_label__in=MANAGED_APPS).select_related("content_type")


# --- Folders ---------------------------------------------------------------------------


ENCLAVE_IN_DOMAIN = "An enclave sits inside a domain."
NOTHING_IN_ENCLAVE = "An enclave contains no domains or enclaves."
TYPE_FIXED = "A folder's type is set when it is created."


class FolderSerializer(BaseModelSerializer):
    parent_folder = ScopedRelatedField(model=Folder, required=False, allow_null=False)
    content_type = serializers.ChoiceField(
        choices=[Folder.ContentType.DOMAIN, Folder.ContentType.ENCLAVE],
        required=False,
        help_text="DO (domain, the default) or EN (enclave, P1-2). Set on create only.",
    )

    class Meta:
        model = Folder
        fields = (
            "id",
            "name",
            "description",
            "content_type",
            "parent_folder",
            "builtin",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("builtin", "created_at", "updated_at")
        validators: ClassVar[list[Any]] = []  # sibling-name uniqueness is checked in validate()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # A new domain without a parent goes under the root (FolderViewSet.get_target_folder): check there.
        parent = attrs.get("parent_folder") or (
            self.instance.parent_folder if self.instance else Folder.get_root_folder()
        )
        name = attrs.get("name", getattr(self.instance, "name", None))
        if self.instance is not None and self.instance.is_root and "parent_folder" in attrs:
            raise ValidationError({"parent_folder": ["The root folder cannot be moved."]})
        # P1-2: the type is set once; an enclave's parent is a domain; nothing goes under an enclave.
        if self.instance is None:
            kind = attrs.setdefault("content_type", Folder.ContentType.DOMAIN)
        else:
            kind = self.instance.content_type
            if attrs.pop("content_type", kind) != kind:
                raise ValidationError({"content_type": [TYPE_FIXED]})
        if parent is not None and parent.is_enclave:
            raise ValidationError({"parent_folder": [NOTHING_IN_ENCLAVE]})
        if kind == Folder.ContentType.ENCLAVE and (
            parent is None or parent.content_type != Folder.ContentType.DOMAIN
        ):
            raise ValidationError({"parent_folder": [ENCLAVE_IN_DOMAIN]})
        if parent is not None and name:
            # Case-insensitive, like control and asset names: "Finance" and "finance" side by side confuse.
            clash = Folder.objects.filter(parent_folder=parent, name__iexact=name)
            if self.instance is not None:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise ValidationError({"name": ["A domain with this name already exists here."]})
        if self.instance is not None and "parent_folder" in attrs:
            new_parent = attrs["parent_folder"]
            if (
                new_parent.pk == self.instance.pk
                or self.instance.get_descendants().filter(pk=new_parent.pk).exists()
            ):
                raise ValidationError({"parent_folder": ["A folder cannot be moved under itself."]})
        if self.instance is not None and self.instance.builtin and "name" in attrs and attrs["name"] != name:
            raise ValidationError({"name": ["Builtin objects cannot be renamed."]})
        return attrs


class FolderViewSet(BaseModelViewSet):
    model = Folder
    serializer_class = FolderSerializer
    filterset_fields: ClassVar = {"content_type": ["exact", "in"], "parent_folder": ["exact"]}
    search_fields: ClassVar = ["name", "description"]
    ordering_fields: ClassVar = ["name", "created_at"]
    ordering: ClassVar = ["name"]

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        parent = validated_data.get("parent_folder") or Folder.get_root_folder()
        validated_data["parent_folder"] = parent
        return parent

    def save_new(self, serializer: Any) -> None:
        serializer.save()  # content_type: validated, DO unless EN was asked for

    def perform_update(self, serializer: Any) -> None:
        instance: Folder = serializer.instance
        new_parent = serializer.validated_data.get("parent_folder")
        if new_parent is not None and new_parent.pk != instance.parent_folder_id:
            if not rbac.is_access_allowed(self.request.user, "add_folder", new_parent):
                raise PermissionDenied("You do not have permission to move this object to that folder.")
        serializer.save()

    @extend_schema(summary="Folders the user can view, as a tree")
    @action(detail=False, methods=["get"])
    def tree(self, request: Request) -> Response:
        folders = list(self.get_queryset().values("id", "name", "content_type", "parent_folder_id"))
        ids = {f["id"] for f in folders}
        nodes = {
            f["id"]: {
                "id": str(f["id"]),
                "name": f["name"],
                "content_type": f["content_type"],
                "children": [],
            }
            for f in folders
        }
        roots: list[dict[str, Any]] = []
        for f in sorted(folders, key=lambda x: x["name"].lower()):
            parent = f["parent_folder_id"]
            (nodes[parent]["children"] if parent in ids else roots).append(nodes[f["id"]])
        return Response(roots)


# --- Users ------------------------------------------------------------------------------


class UserSerializer(BaseModelSerializer):
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    user_groups = ScopedRelatedField(many=True, read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "is_active",
            "is_superuser",
            "user_groups",
            "preferences",
            "first_login",
            "date_joined",
            "last_login",
            "password",
        )
        read_only_fields = (
            "is_superuser",
            "preferences",
            "first_login",
            "date_joined",
            "last_login",
            "is_active",
        )

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        clash = User.objects.filter(email__iexact=value)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError("A user with this email already exists.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        password = attrs.get("password")
        if self.instance is None and not password:
            raise ValidationError({"password": ["An initial password is required."]})
        if password:
            candidate = self.instance or User(email=attrs.get("email", ""))
            try:
                password_validation.validate_password(password, candidate)
            except Exception as exc:
                raise ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))}) from exc
        return attrs

    def create(self, validated_data: dict[str, Any]) -> User:
        password = validated_data.pop("password")
        return User.objects.create_user(password=password, **validated_data)

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        password = validated_data.pop("password", None)
        user: User = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
            AuthToken.objects.filter(user=user).delete()
        return user


class UserDirectorySerializer(serializers.ModelSerializer):
    """What non-administrators may see about other users (OQ-05, ADR-0008)."""

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name")
        read_only_fields = fields


class UserViewSet(BaseModelViewSet):
    model = User
    serializer_class = UserSerializer
    filterset_fields: ClassVar = ["is_active", "user_groups"]
    search_fields: ClassVar = ["email", "first_name", "last_name"]
    ordering_fields: ClassVar = ["email", "last_name", "date_joined"]
    ordering: ClassVar = ["email"]
    permission_overrides: ClassVar = {"deactivate": "change_user"}

    def get_queryset(self) -> Any:
        # P2-4: each row lists its groups; one query for the page, not one per user.
        return super().get_queryset().prefetch_related("user_groups")

    def get_serializer_class(self) -> Any:
        # The OpenAPI generator has no signed-in user and may run on an empty database (CI): it
        # documents the full shape without asking the database whose view this is.
        if getattr(self, "swagger_fake_view", False):
            return UserSerializer
        if rbac.is_access_allowed(self.request.user, "change_user", Folder.get_root_folder_id()):
            return UserSerializer
        return UserDirectorySerializer

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        root = Folder.get_root_folder()
        validated_data["folder"] = root
        return root

    def perform_destroy(self, instance: User) -> None:
        if instance.pk == self.request.user.pk:
            raise PermissionDenied("You cannot delete your own account.")
        instance.delete()

    @extend_schema(
        request=None, responses={200: UserSerializer}, summary="Deactivate a user (revokes tokens)"
    )
    @action(detail=True, methods=["post"])
    def deactivate(self, request: Request, pk: str | None = None) -> Response:
        user = self.get_object()
        if user.pk == request.user.pk:
            raise PermissionDenied("You cannot deactivate your own account.")
        user.is_active = False
        user.save(update_fields=["is_active"])  # signal revokes all tokens (FR-AUTH-12)
        return Response(UserSerializer(user, context=self.get_serializer_context()).data)

    @extend_schema(request=None, responses={200: UserSerializer}, summary="Reactivate a user")
    @action(detail=True, methods=["post"])
    def activate(self, request: Request, pk: str | None = None) -> Response:
        user = self.get_object()
        if not rbac.can_on_object(request.user, "change", user):
            raise PermissionDenied()
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response(UserSerializer(user, context=self.get_serializer_context()).data)


# --- Groups -----------------------------------------------------------------------------


class UserGroupSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    users = serializers.SerializerMethodField()

    class Meta:
        model = UserGroup
        fields = ("id", "name", "folder", "builtin", "users", "created_at", "updated_at")
        read_only_fields = ("builtin", "created_at", "updated_at")

    def get_users(self, obj: UserGroup) -> list[dict[str, str]]:
        visible = rbac.viewable_ids(self.context["request"].user, User)
        return [{"id": str(u.pk), "str": str(u)} for u in obj.users.filter(pk__in=visible)]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and self.instance.builtin:
            if attrs.get("name", self.instance.name) != self.instance.name:
                raise ValidationError({"name": ["Builtin objects cannot be renamed."]})
            if "folder" in attrs and attrs["folder"].pk != self.instance.folder_id:
                raise ValidationError({"folder": ["Builtin groups cannot be moved."]})
        return attrs


class MembersSerializer(serializers.Serializer):
    add = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    remove = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)


class UserGroupViewSet(BaseModelViewSet):
    model = UserGroup
    serializer_class = UserGroupSerializer
    filterset_fields: ClassVar = ["folder", "builtin"]
    search_fields: ClassVar = ["name"]
    ordering_fields: ClassVar = ["name"]
    ordering: ClassVar = ["name"]
    permission_overrides: ClassVar = {"members": "change_usergroup"}

    @extend_schema(
        request=MembersSerializer,
        responses={200: UserGroupSerializer},
        summary="Add or remove members (FR-IAM-07)",
    )
    @action(detail=True, methods=["post"])
    def members(self, request: Request, pk: str | None = None) -> Response:
        group = self.get_object()
        ser = MembersSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        wanted = set(ser.validated_data["add"]) | set(ser.validated_data["remove"])
        visible = set(
            User.objects.filter(pk__in=rbac.viewable_ids(request.user, User))
            .filter(pk__in=wanted)
            .values_list("pk", flat=True)
        )
        missing = wanted - visible
        if missing:
            raise ValidationError({"add": ["Object not found or not accessible."]})
        with transaction.atomic():
            group.users.add(*User.objects.filter(pk__in=ser.validated_data["add"]))
            group.users.remove(*User.objects.filter(pk__in=ser.validated_data["remove"]))
        return Response(self.get_serializer(group).data)


# --- Roles -------------------------------------------------------------------------------


class PermissionCodenameField(serializers.SlugRelatedField):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(slug_field="codename", queryset=managed_permissions(), **kwargs)


class RoleSerializer(BaseModelSerializer):
    permissions = PermissionCodenameField(many=True, required=False)
    # A detail response replaces `permissions` with the caller's rights on the role (like every object),
    # so the codenames also travel as `permission_codenames`, which the app reads and writes.
    permission_codenames = PermissionCodenameField(source="permissions", many=True, required=False)

    class Meta:
        model = Role
        fields = (
            "id",
            "name",
            "description",
            "permissions",
            "permission_codenames",
            "builtin",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("builtin", "created_at", "updated_at")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and self.instance.builtin:
            raise ValidationError({"non_field_errors": ["Builtin roles cannot be changed."]})
        return attrs


class RoleViewSet(BaseModelViewSet):
    model = Role
    serializer_class = RoleSerializer
    search_fields: ClassVar = ["name", "description"]
    ordering_fields: ClassVar = ["name"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().prefetch_related("permissions")

    def get_target_folder(self, validated_data: dict[str, Any]) -> Folder:
        root = Folder.get_root_folder()
        validated_data["folder"] = root
        return root


# --- Role assignments ------------------------------------------------------------------------


class RoleAssignmentSerializer(BaseModelSerializer):
    user = ScopedRelatedField(model=User, required=False, allow_null=True)
    user_group = ScopedRelatedField(model=UserGroup, required=False, allow_null=True)
    role = ScopedRelatedField(model=Role)
    perimeter_folders = ScopedRelatedField(model=Folder, many=True)
    folder = ScopedRelatedField(model=Folder)

    class Meta:
        model = RoleAssignment
        fields = (
            "id",
            "user",
            "user_group",
            "role",
            "perimeter_folders",
            "is_recursive",
            "folder",
            "builtin",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("builtin", "created_at", "updated_at")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None and self.instance.builtin:
            raise ValidationError({"non_field_errors": ["Builtin role assignments cannot be changed."]})
        user = attrs.get("user", getattr(self.instance, "user", None))
        group = attrs.get("user_group", getattr(self.instance, "user_group", None))
        if bool(user) == bool(group):
            raise ValidationError({"non_field_errors": ["Set exactly one of user or user_group."]})
        if "perimeter_folders" in attrs and not attrs["perimeter_folders"]:
            raise ValidationError({"perimeter_folders": ["At least one folder is required."]})
        self._check_no_escalation(attrs)
        return attrs

    def _check_no_escalation(self, attrs: dict[str, Any]) -> None:
        """A non-admin may grant only permissions they already hold on every covered folder."""
        requester = self.context["request"].user
        if rbac.is_admin(requester):
            return
        role: Role = attrs.get("role") or self.instance.role  # type: ignore[union-attr]
        folders = attrs.get("perimeter_folders") or (
            list(self.instance.perimeter_folders.all()) if self.instance else []
        )
        for codename in role.permissions.values_list("codename", flat=True):
            allowed = rbac.allowed_folder_ids(requester, codename)
            if any(f.pk not in allowed for f in folders):
                raise ValidationError(
                    {"role": ["You cannot grant permissions you do not hold on these folders."]}
                )


class RoleAssignmentViewSet(BaseModelViewSet):
    model = RoleAssignment
    serializer_class = RoleAssignmentSerializer
    filterset_fields: ClassVar = ["user", "user_group", "role", "folder"]
    ordering_fields: ClassVar = ["created_at"]
    ordering: ClassVar = ["-created_at"]

    def get_queryset(self) -> Any:
        return (
            super()
            .get_queryset()
            .select_related("role", "user", "user_group", "folder")
            .prefetch_related("perimeter_folders")
        )


# --- Permissions ---------------------------------------------------------------------------------


class PermissionViewSet(viewsets.ViewSet):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        responses={
            200: inline_serializer(
                "PermissionItem",
                {
                    "codename": serializers.CharField(),
                    "name": serializers.CharField(),
                    "model": serializers.CharField(),
                },
                many=True,
            )
        },
        summary="All assignable permissions",
    )
    def list(self, request: Request) -> Response:
        perms = managed_permissions().order_by("content_type__model", "codename")
        return Response(
            [{"codename": p.codename, "name": p.name, "model": p.content_type.model} for p in perms]
        )


# --- Personal access tokens --------------------------------------------------------------------


class PersonalAccessTokenSerializer(serializers.ModelSerializer):
    expiry_days = serializers.IntegerField(write_only=True, min_value=1, max_value=365, default=30)

    class Meta:
        model = PersonalAccessToken
        fields = ("id", "name", "expiry", "created_at", "last_used_at", "expiry_days")
        read_only_fields = ("expiry", "created_at", "last_used_at")


class PersonalAccessTokenViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """FR-AUTH-11. Owner-only; the secret is returned once, on create."""

    serializer_class = PersonalAccessTokenSerializer
    permission_classes = (IsAuthenticated,)
    lookup_value_regex = UUID_REGEX

    def get_queryset(self) -> Any:
        return PersonalAccessToken.objects.filter(
            pk__in=rbac.viewable_ids(self.request.user, PersonalAccessToken)
        )

    @extend_schema(
        responses={
            201: inline_serializer(
                "PatCreated",
                {
                    "id": serializers.UUIDField(),
                    "name": serializers.CharField(),
                    "expiry": serializers.DateTimeField(),
                    "token": serializers.CharField(),
                },
            )
        },
        summary="Create a token; the secret is shown once",
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        days = ser.validated_data["expiry_days"]
        with transaction.atomic():
            owner = request_user(request)
            auth_token, secret = AuthToken.objects.create(user=owner, expiry=timedelta(days=days))
            pat = PersonalAccessToken.objects.create(
                user=owner,
                name=ser.validated_data["name"],
                auth_token=auth_token,
                expiry=auth_token.expiry,
            )
        return Response(
            {"id": str(pat.pk), "name": pat.name, "expiry": pat.expiry, "token": secret},
            status=status.HTTP_201_CREATED,
        )

    def perform_destroy(self, instance: PersonalAccessToken) -> None:
        instance.auth_token.delete()  # cascades to the PAT row


# --- Teams (R2-2) ---------------------------------------------------------------------------------


class TeamSerializer(BaseModelSerializer):
    folder = ScopedRelatedField(model=Folder)
    members = ScopedRelatedField(model=User, many=True, required=False)

    class Meta:
        model = Team
        fields = ("id", "name", "description", "folder", "members", "created_at", "updated_at")
        read_only_fields = ("created_at", "updated_at")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        folder = attrs.get("folder", getattr(self.instance, "folder", None))
        name = attrs.get("name", getattr(self.instance, "name", ""))
        clash = Team.objects.filter(folder=folder, name__iexact=name)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError({"name": ["A team with this name already exists in this domain."]})
        return attrs


class TeamViewSet(BaseModelViewSet):
    model = Team
    serializer_class = TeamSerializer
    filterset_fields: ClassVar = ["folder", "members"]
    search_fields: ClassVar = ["name", "description"]
    ordering_fields: ClassVar = ["name", "created_at"]
    ordering: ClassVar = ["name"]

    def get_queryset(self) -> Any:
        return super().get_queryset().select_related("folder").prefetch_related("members")
