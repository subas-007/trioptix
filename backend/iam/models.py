"""IAM models (Spec §6.1). Authorization decisions live only in iam/rbac.py."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from core.base_models import AbstractBaseModel, FolderMixin, NameDescriptionMixin

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import ManyRelatedManager


class Folder(AbstractBaseModel, NameDescriptionMixin):
    """Root (GL), domain (DO) or enclave (EN). A folder's IAM folder is itself (rbac.get_iam_folder).

    An enclave (P1-2) sits in a domain and holds records like one, but contains no folders, and
    roles inherited from above do not reach its records (iam.rbac).
    """

    class ContentType(models.TextChoices):
        ROOT = "GL", "Global"
        DOMAIN = "DO", "Domain"
        ENCLAVE = "EN", "Enclave"

    content_type = models.CharField(max_length=2, choices=ContentType.choices, default=ContentType.DOMAIN)
    parent_folder = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )
    builtin = models.BooleanField(default=False)

    IAM_SCOPE_FIELD: ClassVar[str] = "self"

    class Meta:
        ordering: ClassVar = ["name"]
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=["content_type"], condition=Q(content_type="GL"), name="iam_folder_single_root"
            ),
            models.UniqueConstraint(fields=["parent_folder", "name"], name="iam_folder_unique_sibling_name"),
            models.CheckConstraint(
                condition=Q(content_type="GL", parent_folder__isnull=True)
                | (~Q(content_type="GL") & Q(parent_folder__isnull=False)),
                name="iam_folder_root_has_no_parent",
            ),
        ]

    @classmethod
    def get_root_folder(cls) -> Folder:
        return cls.objects.get(content_type=cls.ContentType.ROOT)

    @classmethod
    def get_root_folder_id(cls) -> Any:
        return cls.objects.filter(content_type=cls.ContentType.ROOT).values_list("id", flat=True).get()

    @property
    def is_root(self) -> bool:
        return self.content_type == self.ContentType.ROOT

    @property
    def is_enclave(self) -> bool:
        return self.content_type == self.ContentType.ENCLAVE

    @property
    def holds_records(self) -> bool:
        """Domains and enclaves hold records; the root holds only global objects (P1-2)."""
        return self.content_type in (self.ContentType.DOMAIN, self.ContentType.ENCLAVE)

    def get_ancestors(self) -> models.QuerySet[Folder]:
        return Folder.objects.filter(ancestor_links__descendant=self, ancestor_links__depth__gt=0)

    def get_descendants(self) -> models.QuerySet[Folder]:
        return Folder.objects.filter(descendant_links__ancestor=self, descendant_links__depth__gt=0)

    def clean(self) -> None:
        if self.parent_folder_id and self.pk:
            if (
                self.parent_folder_id == self.pk
                or self.get_descendants().filter(pk=self.parent_folder_id).exists()
            ):
                raise ValidationError({"parent_folder": "A folder cannot be moved under itself."})

    def save(self, *args: Any, **kwargs: Any) -> None:
        with transaction.atomic():
            old_parent = None
            if not self._state.adding:
                old_parent = (
                    Folder.objects.filter(pk=self.pk).values_list("parent_folder_id", flat=True).first()
                )
            is_new = self._state.adding
            super().save(*args, **kwargs)
            if is_new:
                FolderAncestor.link_new(self)
            elif old_parent != self.parent_folder_id:
                FolderAncestor.relink_subtree(self)


class FolderAncestor(models.Model):
    """Closure table (ADR-0002). Includes the self-row at depth 0."""

    ancestor = models.ForeignKey(Folder, on_delete=models.CASCADE, related_name="ancestor_links")
    descendant = models.ForeignKey(Folder, on_delete=models.CASCADE, related_name="descendant_links")
    depth = models.PositiveIntegerField()

    IAM_SCOPE_FIELD: ClassVar[str] = "descendant"

    class Meta:
        constraints: ClassVar = [
            models.UniqueConstraint(fields=["ancestor", "descendant"], name="iam_folderancestor_unique")
        ]
        indexes: ClassVar = [models.Index(fields=["descendant", "ancestor"])]

    def __str__(self) -> str:
        return f"{self.ancestor_id} → {self.descendant_id} ({self.depth})"

    @classmethod
    def link_new(cls, folder: Folder) -> None:
        rows: list[FolderAncestor] = [FolderAncestor(ancestor=folder, descendant=folder, depth=0)]
        if folder.parent_folder_id:
            rows += [
                FolderAncestor(ancestor_id=a_id, descendant=folder, depth=d + 1)
                for a_id, d in cls.objects.filter(descendant_id=folder.parent_folder_id).values_list(
                    "ancestor_id", "depth"
                )
            ]
        FolderAncestor.objects.bulk_create(rows)

    @classmethod
    def relink_subtree(cls, folder: Folder) -> None:
        subtree = list(cls.objects.filter(ancestor=folder).values_list("descendant_id", "depth"))
        subtree_ids = [d for d, _ in subtree]
        # drop links from outside ancestors into the subtree
        cls.objects.filter(descendant_id__in=subtree_ids).exclude(ancestor_id__in=subtree_ids).delete()
        if folder.parent_folder_id:
            new_ancestors = list(
                cls.objects.filter(descendant_id=folder.parent_folder_id).values_list("ancestor_id", "depth")
            )
            FolderAncestor.objects.bulk_create(
                [
                    FolderAncestor(ancestor_id=a_id, descendant_id=d_id, depth=a_depth + 1 + d_depth)
                    for a_id, a_depth in new_ancestors
                    for d_id, d_depth in subtree
                ]
            )


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    def _create(self, email: str, password: str | None, **extra: Any) -> User:
        if not email:
            raise ValueError("Email is required.")
        extra.setdefault("folder", Folder.get_root_folder())
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> User:
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email: str, password: str | None = None, **extra: Any) -> User:
        extra["is_superuser"] = True
        user = self._create(email, password, **extra)
        from iam.builtins import add_to_administrators

        add_to_administrators(user)
        return user

    def get_by_natural_key(self, username: str | None) -> User:
        return self.get(email__iexact=username)


def default_preferences() -> dict[str, str]:
    return {"lang": "en", "theme": "system"}


class User(AbstractBaseUser, AbstractBaseModel, FolderMixin):
    email = models.EmailField(max_length=254, unique=True)
    first_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    is_active = models.BooleanField(default=True)
    is_superuser = models.BooleanField(default=False)
    user_groups: models.ManyToManyField[UserGroup, Any] = models.ManyToManyField(
        "UserGroup", blank=True, related_name="users"
    )
    preferences = models.JSONField(default=default_preferences)
    first_login = models.BooleanField(default=True)
    date_joined = models.DateTimeField(default=timezone.now)
    # R3-1: the identity provider's id for this user (SCIM `externalId`), and how the account
    # came to be ("local", or "scim" when an identity provider created it).
    external_id = models.CharField(max_length=255, blank=True, default="")
    source = models.CharField(max_length=10, blank=True, default="local")

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    objects = UserManager()

    class Meta:
        ordering: ClassVar = ["email"]
        constraints: ClassVar = [models.UniqueConstraint(Lower("email"), name="iam_user_email_ci_unique")]

    def __str__(self) -> str:
        full = f"{self.first_name} {self.last_name}".strip()
        return f"{full} <{self.email}>" if full else self.email

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class UserGroup(AbstractBaseModel, FolderMixin):
    name = models.CharField(max_length=200)
    builtin = models.BooleanField(default=False)

    if TYPE_CHECKING:
        users: ManyRelatedManager[User, Any]

    class Meta:
        ordering: ClassVar = ["name"]
        constraints: ClassVar = [
            models.UniqueConstraint(fields=["folder", "name"], name="iam_usergroup_unique")
        ]

    def __str__(self) -> str:
        return self.name


class Role(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    permissions = models.ManyToManyField(Permission, blank=True, related_name="+")
    builtin = models.BooleanField(default=False)

    class Meta:
        ordering: ClassVar = ["name"]
        constraints: ClassVar = [models.UniqueConstraint(fields=["name"], name="iam_role_unique_name")]


class RoleAssignment(AbstractBaseModel, FolderMixin):
    """The single source of truth for access (Spec §6.1)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    user_group = models.ForeignKey(
        UserGroup, null=True, blank=True, on_delete=models.CASCADE, related_name="role_assignments"
    )
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="+")
    perimeter_folders = models.ManyToManyField(Folder, related_name="+")
    is_recursive = models.BooleanField(default=False)
    builtin = models.BooleanField(default=False)

    class Meta:
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=(Q(user__isnull=False) & Q(user_group__isnull=True))
                | (Q(user__isnull=True) & Q(user_group__isnull=False)),
                name="iam_roleassignment_user_xor_group",
            )
        ]

    def __str__(self) -> str:
        who = self.user or self.user_group
        return f"{self.role} → {who}"


class PersonalAccessToken(AbstractBaseModel):
    """Owner-only object (ADR-0004/ADR-0008). Secret shown once at creation."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="personal_access_tokens"
    )
    name = models.CharField(max_length=100)
    auth_token = models.OneToOneField("knox.AuthToken", on_delete=models.CASCADE, related_name="pat")
    expiry = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)

    IAM_SCOPE_FIELD: ClassVar[str] = "user"

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class Team(AbstractBaseModel, FolderMixin, NameDescriptionMixin):
    """A named set of users, used as assignee or owner (R2-2). Membership grants nothing by itself:
    a member sees what is assigned to the team, as an assignee would (ADR-0004)."""

    members: models.ManyToManyField[User, Any] = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="teams"
    )

    class Meta:
        ordering: ClassVar = ["name"]
        constraints: ClassVar = [models.UniqueConstraint(fields=["folder", "name"], name="iam_team_unique")]


class Invitation(AbstractBaseModel, FolderMixin):
    """An email invited into a group (R2-2). The folder is the group's, so who may invite follows
    who manages the group. The token is shown once; only its SHA-256 is kept."""

    email = models.EmailField(max_length=254)
    user_group = models.ForeignKey(UserGroup, on_delete=models.CASCADE, related_name="invitations")
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.email} → {self.user_group}"

    @property
    def state(self) -> str:
        if self.accepted_at:
            return "accepted"
        return "expired" if self.expires_at <= timezone.now() else "pending"


# --- R3-1 sign-in: second factors, SSO and SCIM settings ----------------------------------------


class TotpDevice(AbstractBaseModel):
    """An authenticator app (RFC 6238). Owner-only; the secret is sealed like the hub's secrets.
    `last_step` is the time step of the last accepted code, so a code is never accepted twice."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="totp")
    secret_sealed = models.TextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_step = models.BigIntegerField(default=0)

    IAM_SCOPE_FIELD: ClassVar[str] = "user"

    def __str__(self) -> str:
        return f"TOTP of {self.user_id}"


class RecoveryCode(AbstractBaseModel):
    """A single-use code for when the second factor is lost. Only its SHA-256 is kept."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recovery_codes"
    )
    digest = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)

    IAM_SCOPE_FIELD: ClassVar[str] = "user"

    def __str__(self) -> str:
        return f"Recovery code of {self.user_id}"


class SecurityKey(AbstractBaseModel):
    """A WebAuthn credential (security key or passkey) used as a second factor. Owner-only."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="security_keys")
    name = models.CharField(max_length=100)
    credential_id = models.CharField(max_length=1024, unique=True)  # base64url
    public_key = models.TextField()  # base64url COSE key
    sign_count = models.BigIntegerField(default=0)
    transports = models.JSONField(default=list, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    IAM_SCOPE_FIELD: ClassVar[str] = "user"

    class Meta:
        ordering: ClassVar = ["created_at"]

    def __str__(self) -> str:
        return self.name


class SignInSettings(AbstractBaseModel, FolderMixin):
    """How people sign in (R3-1): one row in the root folder, like the global settings;
    administrators only. Secrets are sealed (Fernet)."""

    class PasswordSignIn(models.TextChoices):
        EVERYONE = "everyone", "Everyone"
        ADMINISTRATORS = "administrators", "Administrators only"

    require_two_factor = models.BooleanField(default=False)
    password_sign_in = models.CharField(
        max_length=20, choices=PasswordSignIn.choices, default=PasswordSignIn.EVERYONE
    )
    # OpenID Connect
    oidc_enabled = models.BooleanField(default=False)
    oidc_label = models.CharField(max_length=100, blank=True, default="")
    oidc_issuer = models.URLField(max_length=500, blank=True, default="")
    oidc_client_id = models.CharField(max_length=500, blank=True, default="")
    oidc_secret_sealed = models.TextField(blank=True, default="")
    oidc_scopes = models.CharField(max_length=500, blank=True, default="openid email profile")
    # SAML 2.0
    saml_enabled = models.BooleanField(default=False)
    saml_label = models.CharField(max_length=100, blank=True, default="")
    saml_idp_entity_id = models.CharField(max_length=500, blank=True, default="")
    saml_idp_sso_url = models.URLField(max_length=500, blank=True, default="")
    saml_idp_certificate = models.TextField(blank=True, default="")
    saml_email_attribute = models.CharField(max_length=200, blank=True, default="")
    # Who may come in through SSO
    sso_create_users = models.BooleanField(default=False)
    sso_default_group = models.ForeignKey(
        UserGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # Where teams created by SCIM live (the root folder when empty)
    scim_team_folder = models.ForeignKey(
        Folder, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name_plural = "sign-in settings"

    def __str__(self) -> str:
        return "Sign-in settings"

    @classmethod
    def load(cls) -> SignInSettings:
        obj = cls.objects.first()
        return obj if obj is not None else cls.objects.create(folder=Folder.get_root_folder())


class ScimToken(AbstractBaseModel, FolderMixin):
    """A bearer token for the SCIM API only (R3-1), in the root folder; administrators only.
    Shown once; only its SHA-256 is kept."""

    name = models.CharField(max_length=100)
    digest = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering: ClassVar = ["-created_at"]

    def __str__(self) -> str:
        return self.name
