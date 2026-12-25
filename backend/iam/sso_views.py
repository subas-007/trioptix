"""SSO and sign-in settings endpoints (R3-1).

Public:
  GET  /iam/sso/providers/        what the sign-in page offers
  POST /iam/sso/oidc/start/       {next} → {url} at the identity provider
  POST /iam/sso/oidc/finish/      {code, state} → token (the web app's callback calls this)
  POST /iam/sso/saml/start/       {next} → {url}
  POST /iam/sso/saml/acs/         the identity provider's form post → 303 to /sso/complete?code=…
  POST /iam/sso/exchange/         {code} → token (single use, two minutes)
  GET  /iam/sso/saml/metadata/    this service provider's metadata

Administrators: GET/PATCH /iam/sign-in-settings/
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import structlog
from django.http import HttpResponse, HttpResponseRedirect
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import request_payload, request_user
from iam import rbac, sso
from iam.models import Folder, SignInSettings, User, UserGroup
from integrations.crypto import mask, seal, unseal

log = structlog.get_logger(__name__)

TokenAndNext = inline_serializer(
    "SsoTokenResponse",
    {
        "token": serializers.CharField(),
        "expiry": serializers.DateTimeField(),
        "next": serializers.CharField(),
    },
)
UrlResponse = inline_serializer("SsoStart", {"url": serializers.CharField()})


def _signed_in(user: User, next_path: str = "/") -> dict[str, Any]:
    from django.utils import timezone

    from iam.auth_views import _token_payload

    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    log.info("sso_sign_in", user=str(user.pk))
    return {**_token_payload(user), "next": next_path}


def _refused(exc: sso.SsoError) -> ValidationError:
    log.info("sso_refused", reason=str(exc))
    return ValidationError({"non_field_errors": [str(exc)]})


class ProvidersView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        responses={
            200: inline_serializer(
                "SsoProviders",
                {
                    "providers": inline_serializer(
                        "SsoProvider",
                        {"kind": serializers.CharField(), "label": serializers.CharField()},
                        many=True,
                    ),
                    "password_sign_in": serializers.CharField(),
                },
            )
        },
        summary="Single sign-on buttons for the sign-in page",
    )
    def get(self, request: Request) -> Response:
        policy = SignInSettings.load()
        providers = []
        if policy.oidc_enabled:
            providers.append({"kind": "oidc", "label": policy.oidc_label or "Single sign-on"})
        if policy.saml_enabled:
            providers.append({"kind": "saml", "label": policy.saml_label or "Single sign-on (SAML)"})
        return Response({"providers": providers, "password_sign_in": policy.password_sign_in})


class OidcStartView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer("SsoStartRequest", {"next": serializers.CharField(required=False)}),
        responses={200: UrlResponse},
        summary="Start an OpenID Connect sign-in",
    )
    def post(self, request: Request) -> Response:
        try:
            return Response({"url": sso.oidc_start(str(request_payload(request).get("next", "/")))})
        except sso.SsoError as exc:
            raise _refused(exc) from exc


class OidcFinishView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer(
            "OidcFinish", {"code": serializers.CharField(), "state": serializers.CharField()}
        ),
        responses={200: TokenAndNext},
        summary="Finish an OpenID Connect sign-in",
    )
    def post(self, request: Request) -> Response:
        body = request_payload(request)
        try:
            done = sso.oidc_finish(str(body.get("code", "")), str(body.get("state", "")))
        except sso.SsoError as exc:
            raise _refused(exc) from exc
        return Response(_signed_in(done.user, done.next))


class SamlStartView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer("SamlStartRequest", {"next": serializers.CharField(required=False)}),
        responses={200: UrlResponse},
        summary="Start a SAML sign-in",
    )
    def post(self, request: Request) -> Response:
        try:
            return Response({"url": sso.saml_start(str(request_payload(request).get("next", "/")))})
        except sso.SsoError as exc:
            raise _refused(exc) from exc


class SamlAcsView(APIView):
    """The identity provider's browser form post lands here; the browser is sent on to the web app."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    parser_classes = (FormParser, MultiPartParser)

    @extend_schema(
        request=inline_serializer(
            "SamlAcs", {"SAMLResponse": serializers.CharField(), "RelayState": serializers.CharField()}
        ),
        responses={303: OpenApiResponse(description="To /sso/complete?code=… or /login?sso_error=…")},
        summary="SAML assertion consumer service",
    )
    def post(self, request: Request) -> HttpResponse:
        app = sso._app()
        form = request.data if isinstance(request.data, dict) else {}
        try:
            done = sso.saml_finish(str(form.get("SAMLResponse", "")), str(form.get("RelayState", "")))
        except sso.SsoError as exc:
            log.info("sso_refused", reason=str(exc))
            return HttpResponseRedirect(f"{app}/login?{urlencode({'sso_error': str(exc)})}", status=303)
        code = sso.new_login_code(done.user, done.next)
        return HttpResponseRedirect(f"{app}/sso/complete?{urlencode({'code': code})}", status=303)


class ExchangeView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=inline_serializer("SsoExchange", {"code": serializers.CharField()}),
        responses={200: TokenAndNext},
        summary="Exchange a single-use sign-in code for a token",
    )
    def post(self, request: Request) -> Response:
        done = sso.redeem_login_code(str(request_payload(request).get("code", "")))
        if done is None:
            raise _refused(sso.SsoError("This sign-in has expired. Start again."))
        return Response(_signed_in(done.user, done.next))


class SamlMetadataView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        responses={(200, "application/samlmetadata+xml"): str}, summary="SAML service provider metadata"
    )
    def get(self, request: Request) -> HttpResponse:
        return HttpResponse(sso.saml_metadata(), content_type="application/samlmetadata+xml")


# --- administrators --------------------------------------------------------------------------------------

EDITABLE = (
    "require_two_factor",
    "password_sign_in",
    "oidc_enabled",
    "oidc_label",
    "oidc_issuer",
    "oidc_client_id",
    "oidc_scopes",
    "saml_enabled",
    "saml_label",
    "saml_idp_entity_id",
    "saml_idp_sso_url",
    "saml_idp_certificate",
    "saml_email_attribute",
    "sso_create_users",
)


class SignInSettingsSerializer(serializers.ModelSerializer):
    oidc_client_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)
    oidc_secret_set = serializers.SerializerMethodField()
    sso_default_group = serializers.PrimaryKeyRelatedField(
        queryset=UserGroup.objects.all(), allow_null=True, required=False
    )
    scim_team_folder = serializers.PrimaryKeyRelatedField(
        queryset=Folder.objects.all(), allow_null=True, required=False
    )
    oidc_redirect_uri = serializers.SerializerMethodField()
    saml_entity_id = serializers.SerializerMethodField()
    saml_acs_url = serializers.SerializerMethodField()

    class Meta:
        model = SignInSettings
        fields = (
            *EDITABLE,
            "oidc_client_secret",
            "oidc_secret_set",
            "sso_default_group",
            "scim_team_folder",
            "oidc_redirect_uri",
            "saml_entity_id",
            "saml_acs_url",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def get_oidc_secret_set(self, obj: SignInSettings) -> str:
        return mask(str(unseal(obj.oidc_secret_sealed).get("client_secret", "")))

    def get_oidc_redirect_uri(self, obj: SignInSettings) -> str:
        return sso.oidc_redirect_uri()

    def get_saml_entity_id(self, obj: SignInSettings) -> str:
        return sso.saml_entity_id()

    def get_saml_acs_url(self, obj: SignInSettings) -> str:
        return sso.saml_acs_url()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        obj = self.instance
        merged = {f: attrs.get(f, getattr(obj, f)) for f in EDITABLE}
        secret = attrs.get("oidc_client_secret")
        has_secret = bool(secret) or (secret is None and bool(obj and obj.oidc_secret_sealed))
        errors: dict[str, list[str]] = {}
        if merged["oidc_enabled"]:
            for field in ("oidc_issuer", "oidc_client_id"):
                if not merged[field]:
                    errors[field] = ["Required to turn OpenID Connect on."]
            if not has_secret:
                errors["oidc_client_secret"] = ["Required to turn OpenID Connect on."]
            if merged["oidc_issuer"] and not str(merged["oidc_issuer"]).startswith("https://"):
                errors["oidc_issuer"] = ["The issuer must be an https:// URL."]
        if merged["saml_enabled"]:
            for field in ("saml_idp_entity_id", "saml_idp_sso_url", "saml_idp_certificate"):
                if not merged[field]:
                    errors[field] = ["Required to turn SAML on."]
            if merged["saml_idp_certificate"] and not sso.valid_certificate(merged["saml_idp_certificate"]):
                errors["saml_idp_certificate"] = ["Paste the certificate in PEM form (BEGIN CERTIFICATE)."]
        if merged["password_sign_in"] == SignInSettings.PasswordSignIn.ADMINISTRATORS and not (
            merged["oidc_enabled"] or merged["saml_enabled"]
        ):
            errors["password_sign_in"] = [
                "Turn single sign-on on first, or nobody but administrators can sign in."
            ]
        if errors:
            raise ValidationError(errors)
        return attrs

    def update(self, instance: SignInSettings, validated: dict[str, Any]) -> SignInSettings:
        secret = validated.pop("oidc_client_secret", None)
        if secret is not None:
            instance.oidc_secret_sealed = seal({"client_secret": secret}) if secret else ""
        return super().update(instance, validated)


class SignInSettingsView(APIView):
    permission_classes = (IsAuthenticated,)

    def _check(self, request: Request) -> None:
        if not rbac.is_admin(request_user(request)):
            raise PermissionDenied()

    @extend_schema(responses={200: SignInSettingsSerializer}, summary="Sign-in settings (administrators)")
    def get(self, request: Request) -> Response:
        self._check(request)
        return Response(SignInSettingsSerializer(SignInSettings.load()).data)

    @extend_schema(
        request=SignInSettingsSerializer,
        responses={200: SignInSettingsSerializer},
        summary="Change the sign-in settings (administrators)",
    )
    def patch(self, request: Request) -> Response:
        self._check(request)
        ser = SignInSettingsSerializer(SignInSettings.load(), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


# --- SCIM tokens (administrators) -----------------------------------------------------------------

ScimTokenItem = inline_serializer(
    "ScimTokenItem",
    {
        "id": serializers.UUIDField(),
        "name": serializers.CharField(),
        "created_at": serializers.DateTimeField(),
        "created_by": serializers.CharField(allow_null=True),
        "last_used_at": serializers.DateTimeField(allow_null=True),
    },
    many=True,
)


def _scim_item(row: Any) -> dict[str, Any]:
    return {
        "id": row.pk,
        "name": row.name,
        "created_at": row.created_at,
        "created_by": row.created_by.email if row.created_by else None,
        "last_used_at": row.last_used_at,
    }


class ScimTokensView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: ScimTokenItem}, summary="SCIM tokens (administrators)")
    def get(self, request: Request) -> Response:
        from iam.models import ScimToken

        if not rbac.is_admin(request_user(request)):
            raise PermissionDenied()
        return Response([_scim_item(r) for r in ScimToken.objects.select_related("created_by")])

    @extend_schema(
        request=inline_serializer("NewScimToken", {"name": serializers.CharField()}),
        responses={
            201: inline_serializer(
                "ScimTokenCreated",
                {
                    "id": serializers.UUIDField(),
                    "name": serializers.CharField(),
                    "token": serializers.CharField(),
                },
            )
        },
        summary="Create a SCIM token; the token is shown once",
    )
    def post(self, request: Request) -> Response:
        from iam import scim

        user = request_user(request)
        if not rbac.is_admin(user):
            raise PermissionDenied()
        name = str(request_payload(request).get("name", "")).strip()[:100]
        if not name:
            raise ValidationError({"name": ["This field is required."]})
        row, token = scim.new_token(name, user)
        return Response({"id": row.pk, "name": row.name, "token": token}, status=201)


class ScimTokenView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={204: None}, summary="Revoke a SCIM token")
    def delete(self, request: Request, pk: str) -> Response:
        from iam.models import ScimToken

        if not rbac.is_admin(request_user(request)):
            raise PermissionDenied()
        ScimToken.objects.filter(pk=pk).delete()
        return Response(status=204)
