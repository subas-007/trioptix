"""SCIM 2.0 provisioning (R3-1, RFC 7643/7644), under /api/scim/v2/.

An identity provider creates, updates and deactivates users and keeps teams (SCIM Groups) in step.
It authenticates with a SCIM token (`Authorization: Bearer …`), which works here and nowhere else;
session tokens and personal access tokens do not work here.

Users: userName is the email; deleting deactivates (history keeps its author). New users have no
password: they sign in through single sign-on, and join the SSO default group when one is set.
Groups are teams in the folder chosen in the sign-in settings (the root folder when none is).
Filters: `userName eq "…"`, `externalId eq "…"`, `displayName eq "…"`.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, status
from rest_framework.authentication import BaseAuthentication
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from iam.models import Folder, ScimToken, SignInSettings, Team, User

USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
GROUP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:Group"
LIST_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:ListResponse"
PATCH_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
ERROR_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:Error"
MAX_COUNT = 200
FILTER = re.compile(r'^\s*(userName|externalId|displayName)\s+eq\s+"((?:[^"\\]|\\.)*)"\s*$', re.IGNORECASE)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(name: str, created_by: User) -> tuple[ScimToken, str]:
    token = "scim_" + secrets.token_urlsafe(32)
    row = ScimToken.objects.create(
        name=name, digest=digest(token), created_by=created_by, folder=Folder.get_root_folder()
    )
    return row, token


class ScimUser:
    """The request's principal: an identity provider, not a person."""

    is_authenticated = True
    is_active = True

    def __init__(self, token: ScimToken) -> None:
        self.token = token
        self.pk = None


class ScimAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[ScimUser, ScimToken] | None:
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.startswith("Bearer "):
            return None
        row = ScimToken.objects.filter(digest=digest(header[7:].strip())).first()
        if row is None:
            raise exceptions.AuthenticationFailed("Invalid SCIM token.")
        now = timezone.now()
        if row.last_used_at is None or now - row.last_used_at > timedelta(minutes=1):
            ScimToken.objects.filter(pk=row.pk).update(last_used_at=now)
        return ScimUser(row), row

    def authenticate_header(self, request: Request) -> str:
        return 'Bearer realm="scim"'


class ScimJSONParser(JSONParser):
    media_type = "application/scim+json"


class ScimJSONRenderer(JSONRenderer):
    media_type = "application/scim+json"


class ScimError(exceptions.APIException):
    def __init__(self, status_code: int, detail: str, scim_type: str = "") -> None:
        self.status_code = status_code
        self.scim_type = scim_type
        super().__init__(detail)


class ScimView(APIView):
    authentication_classes = (ScimAuthentication,)
    permission_classes = ()
    parser_classes = (ScimJSONParser, JSONParser)
    renderer_classes = (ScimJSONRenderer, JSONRenderer)

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        if not isinstance(request.user, ScimUser):
            raise exceptions.NotAuthenticated()

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, ScimError | exceptions.APIException):
            code = getattr(exc, "status_code", 400)
            body: dict[str, Any] = {"schemas": [ERROR_SCHEMA], "status": str(code), "detail": str(exc.detail)}
            if getattr(exc, "scim_type", ""):
                body["scimType"] = exc.scim_type  # type: ignore[attr-defined]
            response = Response(body, status=code)
            if code == 401:
                response["WWW-Authenticate"] = 'Bearer realm="scim"'
            return response
        return super().handle_exception(exc)

    def location(self, request: Request, kind: str, pk: Any) -> str:
        return request.build_absolute_uri(f"/api/scim/v2/{kind}/{pk}")


def _body(request: Request) -> dict[str, Any]:
    data = request.data
    if not isinstance(data, dict):
        raise ScimError(400, "The body must be a JSON object.", "invalidSyntax")
    return data


def _page(request: Request) -> tuple[int, int]:
    try:
        start = max(1, int(request.query_params.get("startIndex", 1)))
        count = min(MAX_COUNT, max(0, int(request.query_params.get("count", 100))))
    except ValueError as exc:
        raise ScimError(400, "startIndex and count must be numbers.", "invalidValue") from exc
    return start, count


def _filter(request: Request, allowed: set[str]) -> tuple[str, str] | None:
    raw = request.query_params.get("filter")
    if not raw:
        return None
    match = FILTER.match(raw)
    if match is None or match.group(1).lower() not in {a.lower() for a in allowed}:
        raise ScimError(
            400, "Only 'attribute eq \"value\"' filters on " + ", ".join(sorted(allowed)), "invalidFilter"
        )
    return match.group(1).lower(), match.group(2).replace('\\"', '"')


def _list(request: Request, resources: list[dict[str, Any]], total: int, start: int) -> Response:
    return Response(
        {
            "schemas": [LIST_SCHEMA],
            "totalResults": total,
            "startIndex": start,
            "itemsPerPage": len(resources),
            "Resources": resources,
        }
    )


# --- Users ------------------------------------------------------------------------------------------------


def user_json(view: ScimView, request: Request, user: User) -> dict[str, Any]:
    return {
        "schemas": [USER_SCHEMA],
        "id": str(user.pk),
        "externalId": user.external_id or None,
        "userName": user.email,
        "name": {"givenName": user.first_name, "familyName": user.last_name},
        "displayName": f"{user.first_name} {user.last_name}".strip() or user.email,
        "emails": [{"value": user.email, "primary": True, "type": "work"}],
        "active": user.is_active,
        "groups": [{"value": str(t.pk), "display": t.name} for t in user.teams.all()],
        "meta": {
            "resourceType": "User",
            "created": user.date_joined.isoformat(),
            "lastModified": user.updated_at.isoformat(),
            "location": view.location(request, "Users", user.pk),
        },
    }


def _email_of(data: dict[str, Any]) -> str:
    name = data.get("userName")
    if isinstance(name, str) and "@" in name:
        return name.strip().lower()
    for email in data.get("emails") or []:
        if isinstance(email, dict) and isinstance(email.get("value"), str) and "@" in email["value"]:
            return email["value"].strip().lower()
    raise ScimError(400, "userName must be an email address.", "invalidValue")


def _apply_user(user: User, data: dict[str, Any]) -> None:
    if "name" in data and isinstance(data["name"], dict):
        user.first_name = str(data["name"].get("givenName") or "")[:150]
        user.last_name = str(data["name"].get("familyName") or "")[:150]
    if "externalId" in data:
        user.external_id = str(data["externalId"] or "")[:255]
    if "active" in data:
        if not isinstance(data["active"], bool):
            raise ScimError(400, "active must be true or false.", "invalidValue")
        user.is_active = data["active"]


def _scim_user(pk: str) -> User:
    user = User.objects.filter(pk=pk).first() if _uuid(pk) else None
    if user is None:
        raise ScimError(404, "User not found.")
    return user


def _uuid(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F-]{36}", str(value)))


class UsersView(ScimView):
    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        start, count = _page(request)
        users = User.objects.order_by("date_joined", "pk")
        found = _filter(request, {"userName", "externalId"})
        if found:
            attr, value = found
            users = (
                users.filter(email__iexact=value) if attr == "username" else users.filter(external_id=value)
            )
        total = users.count()
        page = users.prefetch_related("teams")[start - 1 : start - 1 + count]
        return _list(request, [user_json(self, request, u) for u in page], total, start)

    @extend_schema(exclude=True)
    def post(self, request: Request) -> Response:
        data = _body(request)
        email = _email_of(data)
        if User.objects.filter(email__iexact=email).exists():
            raise ScimError(409, "A user with this userName already exists.", "uniqueness")
        policy = SignInSettings.load()
        with transaction.atomic():
            user = User.objects.create_user(email=email, password=None, first_login=False, source="scim")
            _apply_user(user, data)
            user.save()
            if policy.sso_default_group is not None:
                policy.sso_default_group.users.add(user)
        return Response(user_json(self, request, user), status=status.HTTP_201_CREATED)


class UserView(ScimView):
    @extend_schema(exclude=True)
    def get(self, request: Request, pk: str) -> Response:
        return Response(user_json(self, request, _scim_user(pk)))

    @extend_schema(exclude=True)
    def put(self, request: Request, pk: str) -> Response:
        user = _scim_user(pk)
        data = _body(request)
        email = _email_of(data)
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise ScimError(409, "A user with this userName already exists.", "uniqueness")
        user.email = email
        _apply_user(user, {"name": {}, "externalId": "", **data})
        user.save()
        return Response(user_json(self, request, user))

    @extend_schema(exclude=True)
    def patch(self, request: Request, pk: str) -> Response:
        user = _scim_user(pk)
        for op in _operations(request):
            kind, path, value = op
            if kind not in {"replace", "add"}:
                raise ScimError(400, "Users accept add and replace.", "invalidPath")
            changes = value if path == "" and isinstance(value, dict) else {path: value}
            for key, item in changes.items():
                key = key.split(":")[-1] if key.startswith("urn:") else key
                if key == "active":
                    _apply_user(user, {"active": item})
                elif key == "externalId":
                    _apply_user(user, {"externalId": item})
                elif key in {"name.givenName", "name.familyName"}:
                    setattr(
                        user,
                        "first_name" if key.endswith("givenName") else "last_name",
                        str(item or "")[:150],
                    )
                elif key == "name" and isinstance(item, dict):
                    _apply_user(
                        user, {"name": {"givenName": user.first_name, "familyName": user.last_name, **item}}
                    )
                elif key == "userName":
                    email = _email_of({"userName": item})
                    if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
                        raise ScimError(409, "A user with this userName already exists.", "uniqueness")
                    user.email = email
                elif key in {"displayName", "emails", 'emails[type eq "work"].value'}:
                    continue  # derived from userName and name here
                else:
                    raise ScimError(400, f"Unsupported attribute: {key}", "invalidPath")
        user.save()
        return Response(user_json(self, request, user))

    @extend_schema(exclude=True)
    def delete(self, request: Request, pk: str) -> Response:
        user = _scim_user(pk)
        user.is_active = False  # never deleted: their records keep their author
        user.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


def _operations(request: Request) -> list[tuple[str, str, Any]]:
    data = _body(request)
    ops = data.get("Operations")
    if not isinstance(ops, list) or not ops:
        raise ScimError(400, "Operations is required.", "invalidSyntax")
    out = []
    for op in ops:
        if not isinstance(op, dict):
            raise ScimError(400, "Each operation must be an object.", "invalidSyntax")
        out.append((str(op.get("op", "")).lower(), str(op.get("path") or ""), op.get("value")))
    return out


# --- Groups (teams) -------------------------------------------------------------------------------


def _team_folder() -> Folder:
    return SignInSettings.load().scim_team_folder or Folder.get_root_folder()


def group_json(view: ScimView, request: Request, team: Team) -> dict[str, Any]:
    return {
        "schemas": [GROUP_SCHEMA],
        "id": str(team.pk),
        "displayName": team.name,
        "members": [{"value": str(u.pk), "display": u.email} for u in team.members.all()],
        "meta": {
            "resourceType": "Group",
            "created": team.created_at.isoformat(),
            "lastModified": team.updated_at.isoformat(),
            "location": view.location(request, "Groups", team.pk),
        },
    }


def _members(value: Any) -> list[User]:
    if not isinstance(value, list):
        value = [value] if isinstance(value, dict) else []
    ids = [str(v.get("value")) for v in value if isinstance(v, dict) and _uuid(str(v.get("value")))]
    users = list(User.objects.filter(pk__in=ids))
    if len(users) != len(set(ids)):
        raise ScimError(400, "A member is not a known user.", "invalidValue")
    return users


def _scim_team(pk: str) -> Team:
    team = Team.objects.filter(pk=pk, folder=_team_folder()).first() if _uuid(pk) else None
    if team is None:
        raise ScimError(404, "Group not found.")
    return team


class GroupsView(ScimView):
    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        start, count = _page(request)
        teams = Team.objects.filter(folder=_team_folder()).order_by("name", "pk")
        found = _filter(request, {"displayName"})
        if found:
            teams = teams.filter(name=found[1])
        total = teams.count()
        page = teams.prefetch_related("members")[start - 1 : start - 1 + count]
        return _list(request, [group_json(self, request, t) for t in page], total, start)

    @extend_schema(exclude=True)
    def post(self, request: Request) -> Response:
        data = _body(request)
        name = str(data.get("displayName") or "").strip()[:200]
        if not name:
            raise ScimError(400, "displayName is required.", "invalidValue")
        members = _members(data.get("members", []))
        try:
            with transaction.atomic():
                team = Team.objects.create(name=name, folder=_team_folder())
                team.members.set(members)
        except IntegrityError as exc:
            raise ScimError(409, "A group with this displayName already exists.", "uniqueness") from exc
        return Response(group_json(self, request, team), status=status.HTTP_201_CREATED)


class GroupView(ScimView):
    @extend_schema(exclude=True)
    def get(self, request: Request, pk: str) -> Response:
        return Response(group_json(self, request, _scim_team(pk)))

    @extend_schema(exclude=True)
    def put(self, request: Request, pk: str) -> Response:
        team = _scim_team(pk)
        data = _body(request)
        name = str(data.get("displayName") or team.name).strip()[:200]
        try:
            with transaction.atomic():
                team.name = name
                team.save()
                team.members.set(_members(data.get("members", [])))
        except IntegrityError as exc:
            raise ScimError(409, "A group with this displayName already exists.", "uniqueness") from exc
        return Response(group_json(self, request, team))

    @extend_schema(exclude=True)
    def patch(self, request: Request, pk: str) -> Response:
        team = _scim_team(pk)
        with transaction.atomic():
            for kind, path, value in _operations(request):
                member_path = re.fullmatch(r'members\[value eq "([0-9a-fA-F-]{36})"\]', path)
                if path == "members" or (
                    path == "" and kind != "remove" and isinstance(value, dict) and "members" in value
                ):
                    users = _members(value["members"] if path == "" else value)
                    if kind == "add":
                        team.members.add(*users)
                    elif kind == "replace":
                        team.members.set(users)
                    elif kind == "remove":
                        team.members.remove(*users) if users else team.members.clear()
                    else:
                        raise ScimError(400, f"Unsupported operation: {kind}", "invalidSyntax")
                elif member_path and kind == "remove":
                    team.members.remove(*User.objects.filter(pk=member_path.group(1)))
                elif path == "displayName" or (
                    path == "" and isinstance(value, dict) and "displayName" in value
                ):
                    if kind not in {"replace", "add"}:
                        raise ScimError(400, "displayName can only be replaced.", "invalidPath")
                    team.name = str(value["displayName"] if path == "" else value).strip()[:200]
                    try:
                        with transaction.atomic():
                            team.save()
                    except IntegrityError as exc:
                        raise ScimError(
                            409, "A group with this displayName already exists.", "uniqueness"
                        ) from exc
                else:
                    raise ScimError(400, f"Unsupported attribute: {path or 'value'}", "invalidPath")
        return Response(group_json(self, request, team))

    @extend_schema(exclude=True)
    def delete(self, request: Request, pk: str) -> Response:
        _scim_team(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- discovery ------------------------------------------------------------------------------------


class ServiceProviderConfigView(ScimView):
    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        return Response(
            {
                "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
                "patch": {"supported": True},
                "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
                "filter": {"supported": True, "maxResults": MAX_COUNT},
                "changePassword": {"supported": False},
                "sort": {"supported": False},
                "etag": {"supported": False},
                "authenticationSchemes": [
                    {
                        "type": "oauthbearertoken",
                        "name": "Bearer token",
                        "description": "A SCIM token from Trioptix.",
                    }
                ],
            }
        )


class ResourceTypesView(ScimView):
    @extend_schema(exclude=True)
    def get(self, request: Request) -> Response:
        types = [
            {"id": "User", "name": "User", "endpoint": "/Users", "schema": USER_SCHEMA},
            {"id": "Group", "name": "Group", "endpoint": "/Groups", "schema": GROUP_SCHEMA},
        ]
        resources = [{"schemas": ["urn:ietf:params:scim:schemas:core:2.0:ResourceType"], **t} for t in types]
        return _list(request, resources, len(resources), 1)
