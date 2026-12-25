"""Single sign-on (R3-1): OpenID Connect and SAML 2.0, one provider of each.

Both end the same way: a verified email that names an active account (or creates one when the
administrator allows it), then a session token. SSO users skip the local second factor; their
identity provider owns it.

OIDC: authorization code with PKCE (S256), a random state (single use, ten minutes) and a nonce.
The ID token's signature is checked against the provider's published keys, with its issuer,
audience, expiry and nonce. Every request to the provider passes the integration hub's address
guard, without redirects.

SAML: SP-initiated only. The assertion must be signed with the configured certificate; only the
signed element is read. Issuer, audience, recipient, time window and `InResponseTo` are checked,
and an assertion is accepted once.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from cryptography import x509
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from lxml import etree
from signxml import InvalidInput, InvalidSignature, XMLVerifier

from iam.models import SignInSettings, User
from integrations.client import Blocked, _peer_allowed, check_url, guarded_transport
from integrations.crypto import unseal

STATE_SECONDS = 10 * 60
CODE_SECONDS = 2 * 60
CLOCK_SKEW = timedelta(minutes=2)
OIDC_ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"]

#: Replaced by tests with an httpx.MockTransport.
TRANSPORT: httpx.BaseTransport | None = None


class SsoError(Exception):
    """Sign-in refused; the message is safe to show."""


GENERIC = "Single sign-on failed. Try again, or ask your administrator."
NO_ACCOUNT = "There is no account for this email. Ask an administrator for an invitation."


def _app() -> str:
    return settings.APP_URL.rstrip("/")


def oidc_redirect_uri() -> str:
    return f"{_app()}/sso/oidc/callback"


def saml_entity_id() -> str:
    return f"{_app()}/api/iam/sso/saml/metadata/"


def saml_acs_url() -> str:
    return f"{_app()}/api/iam/sso/saml/acs/"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _get(url: str, **kwargs: Any) -> httpx.Response:
    return _request("GET", url, **kwargs)


def _request(method: str, url: str, **kwargs: Any) -> httpx.Response:
    try:
        check_url(url)
    except (Blocked, LookupError) as exc:
        raise SsoError(f"The identity provider cannot be reached: {exc}") from exc
    with httpx.Client(
        timeout=httpx.Timeout(settings.INTEGRATIONS_TIMEOUT_SECONDS),
        follow_redirects=False,
        transport=TRANSPORT or guarded_transport(),
    ) as client:
        try:
            response = client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise SsoError("The identity provider did not answer.") from exc
    if not _peer_allowed(response):
        raise SsoError("The identity provider resolved to an internal address.")
    return response


# --- accounts -------------------------------------------------------------------------------------------


def account_for(email: str, policy: SignInSettings) -> User:
    """The active account with this email, or a new one when the administrator allows it."""
    email = email.strip()
    if "@" not in email:
        raise SsoError(GENERIC)
    user = User.objects.filter(email__iexact=email).first()
    if user is not None:
        if not user.is_active:
            raise SsoError(NO_ACCOUNT)
        return user
    if not policy.sso_create_users:
        raise SsoError(NO_ACCOUNT)
    with transaction.atomic():
        user = User.objects.create_user(email=email, password=None, first_login=False, source="sso")
        if policy.sso_default_group is not None:
            policy.sso_default_group.users.add(user)
    return user


def new_login_code(user: User, next_path: str = "/") -> str:
    """A single-use code (two minutes) the web app exchanges for a token: the SAML hop."""
    code = secrets.token_urlsafe(32)
    cache.set(
        "sso-code:" + _digest(code),
        {"user": str(user.pk), "next": _safe_next(next_path)},
        timeout=CODE_SECONDS,
    )
    return code


def redeem_login_code(code: str) -> Finished | None:
    if not isinstance(code, str) or not code:
        return None
    key = "sso-code:" + _digest(code)
    saved = cache.get(key)
    cache.delete(key)
    if not isinstance(saved, dict):
        return None
    user = User.objects.filter(pk=str(saved.get("user", "")), is_active=True).first()
    return Finished(user, str(saved.get("next", "/"))) if user is not None else None


def _remember_state(prefix: str, data: dict[str, Any]) -> str:
    state = secrets.token_urlsafe(32)
    cache.set(f"{prefix}:{_digest(state)}", data, timeout=STATE_SECONDS)
    return state


def _take_state(prefix: str, state: str) -> dict[str, Any] | None:
    if not isinstance(state, str) or not state:
        return None
    key = f"{prefix}:{_digest(state)}"
    data = cache.get(key)
    cache.delete(key)
    return data if isinstance(data, dict) else None


def _safe_next(value: str) -> str:
    return value if isinstance(value, str) and value.startswith("/") and not value.startswith("//") else "/"


# --- OpenID Connect ----------------------------------------------------------------------------------------


def _discovery(issuer: str) -> dict[str, Any]:
    key = "oidc-discovery:" + _digest(issuer)
    found = cache.get(key)
    if isinstance(found, dict):
        return found
    response = _get(issuer.rstrip("/") + "/.well-known/openid-configuration")
    if response.status_code != 200:
        raise SsoError("The identity provider's configuration could not be read.")
    try:
        data = response.json()
    except ValueError as exc:
        raise SsoError("The identity provider's configuration could not be read.") from exc
    needed = ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri")
    if not isinstance(data, dict) or any(not isinstance(data.get(k), str) for k in needed):
        raise SsoError("The identity provider's configuration is incomplete.")
    if data["issuer"].rstrip("/") != issuer.rstrip("/"):
        raise SsoError("The identity provider's issuer does not match the configured one.")
    cache.set(key, data, timeout=3600)
    return data


def oidc_start(next_path: str = "/") -> str:
    policy = SignInSettings.load()
    if not policy.oidc_enabled:
        raise SsoError(GENERIC)
    meta = _discovery(policy.oidc_issuer)
    verifier = secrets.token_urlsafe(48)
    nonce = secrets.token_urlsafe(24)
    state = _remember_state(
        "oidc-state", {"verifier": verifier, "nonce": nonce, "next": _safe_next(next_path)}
    )
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode(
        {
            "response_type": "code",
            "client_id": policy.oidc_client_id,
            "redirect_uri": oidc_redirect_uri(),
            "scope": policy.oidc_scopes or "openid email",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    sep = "&" if "?" in meta["authorization_endpoint"] else "?"
    return f"{meta['authorization_endpoint']}{sep}{query}"


@dataclass
class Finished:
    user: User
    next: str


def oidc_finish(code: str, state: str) -> Finished:
    policy = SignInSettings.load()
    if not policy.oidc_enabled:
        raise SsoError(GENERIC)
    saved = _take_state("oidc-state", state)
    if saved is None:
        raise SsoError("This sign-in has expired. Start again.")
    if not isinstance(code, str) or not code:
        raise SsoError(GENERIC)
    meta = _discovery(policy.oidc_issuer)
    secret = str(unseal(policy.oidc_secret_sealed).get("client_secret", ""))
    response = _request(
        "POST",
        meta["token_endpoint"],
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": oidc_redirect_uri(),
            "code_verifier": saved["verifier"],
        },
        auth=(policy.oidc_client_id, secret),
        headers={"Accept": "application/json"},
    )
    try:
        body = response.json()
    except ValueError:
        body = {}
    id_token = body.get("id_token") if isinstance(body, dict) else None
    if response.status_code != 200 or not isinstance(id_token, str):
        raise SsoError(GENERIC)
    claims = _verify_id_token(id_token, meta, policy.oidc_client_id, saved["nonce"])
    email = claims.get("email")
    if not isinstance(email, str) or claims.get("email_verified") is False:
        raise SsoError("The identity provider did not give a verified email.")
    return Finished(account_for(email, policy), saved["next"])


def _verify_id_token(token: str, meta: dict[str, Any], client_id: str, nonce: str) -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise SsoError(GENERIC) from exc
    if header.get("alg") not in OIDC_ALGORITHMS:
        raise SsoError(GENERIC)
    response = _get(meta["jwks_uri"])
    try:
        keys = jwt.PyJWKSet.from_dict(response.json())
    except (ValueError, jwt.PyJWTError) as exc:
        raise SsoError("The identity provider's keys could not be read.") from exc
    kid = header.get("kid")
    candidates = [k for k in keys.keys if kid is None or k.key_id == kid]
    for key in candidates:
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=[header["alg"]],
                audience=client_id,
                issuer=meta["issuer"],
                leeway=int(CLOCK_SKEW.total_seconds()),
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError:
            continue
        if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
            raise SsoError(GENERIC)
        return claims
    raise SsoError(GENERIC)


# --- SAML 2.0 -------------------------------------------------------------------------------------

NS = {
    "samlp": "urn:oasis:names:tc:SAML:2.0:protocol",
    "saml": "urn:oasis:names:tc:SAML:2.0:assertion",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
}
SUCCESS = "urn:oasis:names:tc:SAML:2.0:status:Success"
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, remove_comments=True)


def _now() -> datetime:
    return timezone.now().astimezone(UTC)


def _time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SsoError(GENERIC) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def saml_start(next_path: str = "/") -> str:
    policy = SignInSettings.load()
    if not policy.saml_enabled:
        raise SsoError(GENERIC)
    request_id = "_" + secrets.token_hex(20)
    issued = _now().strftime("%Y-%m-%dT%H:%M:%SZ")
    xml = (
        f'<samlp:AuthnRequest xmlns:samlp="{NS["samlp"]}" xmlns:saml="{NS["saml"]}" ID="{request_id}" '
        f'Version="2.0" IssueInstant="{issued}" Destination="{policy.saml_idp_sso_url}" '
        f'AssertionConsumerServiceURL="{saml_acs_url()}" '
        f'ProtocolBinding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST">'
        f"<saml:Issuer>{saml_entity_id()}</saml:Issuer></samlp:AuthnRequest>"
    )
    deflated = zlib.compress(xml.encode())[2:-4]  # raw DEFLATE (HTTP-Redirect binding)
    relay = _remember_state("saml-state", {"request_id": request_id, "next": _safe_next(next_path)})
    query = urlencode({"SAMLRequest": base64.b64encode(deflated).decode(), "RelayState": relay})
    sep = "&" if "?" in policy.saml_idp_sso_url else "?"
    return f"{policy.saml_idp_sso_url}{sep}{query}"


def saml_finish(saml_response: str, relay_state: str) -> Finished:
    policy = SignInSettings.load()
    if not policy.saml_enabled:
        raise SsoError(GENERIC)
    saved = _take_state("saml-state", relay_state)
    if saved is None:
        raise SsoError("This sign-in has expired. Start again.")
    try:
        raw = base64.b64decode(saml_response, validate=True)
        document = etree.fromstring(raw, parser=_PARSER)
    except (ValueError, etree.XMLSyntaxError) as exc:
        raise SsoError(GENERIC) from exc
    if document.tag != f"{{{NS['samlp']}}}Response":
        raise SsoError(GENERIC)
    status = document.find("samlp:Status/samlp:StatusCode", NS)
    if status is None or status.get("Value") != SUCCESS:
        raise SsoError(GENERIC)
    destination = document.get("Destination")
    if destination and destination != saml_acs_url():
        raise SsoError(GENERIC)
    assertions = document.findall("saml:Assertion", NS)
    if len(assertions) != 1:
        raise SsoError(GENERIC)
    try:
        verified = XMLVerifier().verify(
            assertions[0], x509_cert=policy.saml_idp_certificate, ignore_ambiguous_key_info=True
        )
    except (InvalidSignature, InvalidInput, ValueError) as exc:
        raise SsoError("The identity provider's signature is not valid.") from exc
    if isinstance(verified, list):  # only with expect_references > 1, which is not used
        raise SsoError(GENERIC)
    assertion = verified.signed_xml  # read only what was signed
    if assertion is None or assertion.tag != f"{{{NS['saml']}}}Assertion":
        raise SsoError(GENERIC)
    email = _check_assertion(assertion, policy, saved["request_id"])
    return Finished(account_for(email, policy), saved["next"])


def _check_assertion(assertion: Any, policy: SignInSettings, request_id: str) -> str:
    now = _now()
    issuer = assertion.findtext("saml:Issuer", namespaces=NS)
    if (issuer or "").strip() != policy.saml_idp_entity_id.strip():
        raise SsoError(GENERIC)
    conditions = assertion.find("saml:Conditions", NS)
    if conditions is None:
        raise SsoError(GENERIC)
    not_before, not_after = _time(conditions.get("NotBefore")), _time(conditions.get("NotOnOrAfter"))
    if not_after is None or now >= not_after + CLOCK_SKEW or (not_before and now < not_before - CLOCK_SKEW):
        raise SsoError("The identity provider's answer has expired. Try again.")
    audiences = [
        a.text.strip() for a in conditions.findall("saml:AudienceRestriction/saml:Audience", NS) if a.text
    ]
    if saml_entity_id() not in audiences:
        raise SsoError(GENERIC)
    subject = assertion.find("saml:Subject", NS)
    data = (
        None if subject is None else subject.find("saml:SubjectConfirmation/saml:SubjectConfirmationData", NS)
    )
    if data is None or data.get("Recipient") != saml_acs_url() or data.get("InResponseTo") != request_id:
        raise SsoError(GENERIC)
    confirm_after = _time(data.get("NotOnOrAfter"))
    if confirm_after is None or now >= confirm_after + CLOCK_SKEW:
        raise SsoError("The identity provider's answer has expired. Try again.")
    assertion_id = assertion.get("ID") or ""
    replay_key = "saml-assertion:" + _digest(f"{issuer}|{assertion_id}")
    if not assertion_id or not cache.add(
        replay_key, 1, timeout=int((not_after - now + CLOCK_SKEW).total_seconds()) + 1
    ):
        raise SsoError("This sign-in has already been used.")
    return _email(assertion, subject, policy)


def _email(assertion: Any, subject: Any, policy: SignInSettings) -> str:
    wanted = policy.saml_email_attribute.strip()
    if wanted:
        for attribute in assertion.findall("saml:AttributeStatement/saml:Attribute", NS):
            if attribute.get("Name") == wanted:
                value = attribute.findtext("saml:AttributeValue", namespaces=NS)
                if value and value.strip():
                    return value.strip()
        raise SsoError("The identity provider did not send an email.")
    name_id = subject.findtext("saml:NameID", namespaces=NS) if subject is not None else None
    if not name_id or "@" not in name_id:
        raise SsoError("The identity provider did not send an email.")
    return name_id.strip()


def saml_metadata() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata" entityID="{saml_entity_id()}">'
        '<md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
        'protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">'
        "<md:NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</md:NameIDFormat>"
        '<md:AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" '
        f'Location="{saml_acs_url()}" index="0" isDefault="true"/>'
        "</md:SPSSODescriptor></md:EntityDescriptor>"
    )


def valid_certificate(pem: str) -> bool:
    try:
        x509.load_pem_x509_certificate(pem.strip().encode())
    except ValueError:
        return False
    return True
