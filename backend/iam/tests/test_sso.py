"""R3-1 exit gate 3: single sign-on (docs/14-R3-Plan.md).

OIDC against a mock provider with its own key set: a valid sign-in works; a bad signature, a
wrong audience, an expired token, a wrong nonce or a reused state is refused. SAML with assertions
signed by a test certificate: a valid one works; an unsigned, altered, expired, replayed, foreign
or misdirected one is refused.
"""

from __future__ import annotations

import base64
import json
import time
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree
from rest_framework.test import APIClient
from signxml import XMLSigner

from conftest import PASSWORD
from iam import sso
from iam.models import SignInSettings, User, UserGroup

pytestmark = pytest.mark.django_db

ISSUER = "https://idp.example.test"
CLIENT_ID = "trioptix-app"


@pytest.fixture(autouse=True)
def _no_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sso, "check_url", lambda url: "idp.example.test")


def _key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeIdP:
    """Discovery, token and JWKS endpoints; the ID token is built per test."""

    def __init__(self) -> None:
        self.key = _key()
        self.claims: dict[str, Any] = {}
        self.signing_key: Any = self.key
        self.codes_seen: list[str] = []

    def id_token(self) -> str:
        return jwt.encode(self.claims, self.signing_key, algorithm="RS256", headers={"kid": "k1"})

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token",
                    "jwks_uri": f"{ISSUER}/jwks",
                },
            )
        if url == f"{ISSUER}/jwks":
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1", "use": "sig", "alg": "RS256"}]})
        if url == f"{ISSUER}/token":
            form = parse_qs(request.content.decode())
            self.codes_seen.append(form["code"][0])
            assert form["code_verifier"][0]  # PKCE
            assert request.headers["Authorization"].startswith("Basic ")
            return httpx.Response(200, json={"access_token": "x", "id_token": self.id_token()})
        return httpx.Response(404)


@pytest.fixture
def idp(monkeypatch: pytest.MonkeyPatch) -> FakeIdP:
    fake = FakeIdP()
    monkeypatch.setattr(sso, "TRANSPORT", httpx.MockTransport(fake.handler))
    return fake


@pytest.fixture
def oidc(admin_client: Any) -> None:
    res = admin_client.patch(
        "/api/iam/sign-in-settings/",
        {
            "oidc_enabled": True,
            "oidc_label": "Company login",
            "oidc_issuer": ISSUER,
            "oidc_client_id": CLIENT_ID,
            "oidc_client_secret": "s3cret-value-long",
        },
        format="json",
    )
    assert res.status_code == 200, res.content
    assert res.data["oidc_secret_set"].startswith("••••") and "oidc_client_secret" not in res.data


def _start() -> dict[str, str]:
    res = APIClient().post("/api/iam/sso/oidc/start/", {"next": "/audits"}, format="json")
    assert res.status_code == 200, res.content
    query = {k: v[0] for k, v in parse_qs(urlsplit(res.data["url"]).query).items()}
    assert query["code_challenge_method"] == "S256" and query["redirect_uri"].endswith("/sso/oidc/callback")
    return query


def _claims(query: dict[str, str], **over: Any) -> dict[str, Any]:
    now = int(time.time())
    return {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "sub": "abc",
        "iat": now,
        "exp": now + 300,
        "nonce": query["nonce"],
        "email": "ana@example.test",
        "email_verified": True,
        **over,
    }


def _finish(query: dict[str, str], code: str = "code-1") -> Any:
    return APIClient().post(
        "/api/iam/sso/oidc/finish/", {"code": code, "state": query["state"]}, format="json"
    )


def test_oidc_valid_sign_in(make_user: Any, idp: FakeIdP, oidc: None) -> None:
    make_user("ana@example.test")
    providers = APIClient().get("/api/iam/sso/providers/").data
    assert providers["providers"] == [{"kind": "oidc", "label": "Company login"}]
    query = _start()
    idp.claims = _claims(query)
    res = _finish(query)
    assert res.status_code == 200, res.content
    assert res.data["token"] and res.data["next"] == "/audits"
    # The state is single use.
    assert _finish(query).status_code == 400


@pytest.mark.parametrize(
    "case",
    ["bad_signature", "wrong_audience", "expired", "wrong_nonce", "wrong_issuer", "unverified_email"],
)
def test_oidc_refusals(make_user: Any, idp: FakeIdP, oidc: None, case: str) -> None:
    make_user("ana@example.test")
    query = _start()
    over: dict[str, Any] = {
        "wrong_audience": {"aud": "someone-else"},
        "expired": {"exp": int(time.time()) - 3600, "iat": int(time.time()) - 7200},
        "wrong_nonce": {"nonce": "not-the-nonce"},
        "wrong_issuer": {"iss": "https://evil.example"},
        "unverified_email": {"email_verified": False},
    }.get(case, {})
    idp.claims = _claims(query, **over)
    if case == "bad_signature":
        idp.signing_key = _key()
    res = _finish(query)
    assert res.status_code == 400 and "token" not in res.data


def test_oidc_unknown_email_and_creation(make_user: Any, idp: FakeIdP, oidc: None, admin_client: Any) -> None:
    query = _start()
    idp.claims = _claims(query, email="new@example.test")
    res = _finish(query)
    assert res.status_code == 400 and "invitation" in str(res.data)
    assert not User.objects.filter(email="new@example.test").exists()

    group = UserGroup.objects.filter(builtin=True).first()
    admin_client.patch(
        "/api/iam/sign-in-settings/",
        {"sso_create_users": True, "sso_default_group": str(group.pk)},
        format="json",
    )
    query = _start()
    idp.claims = _claims(query, email="new@example.test")
    assert _finish(query).status_code == 200
    user = User.objects.get(email="new@example.test")
    assert not user.has_usable_password() and group in user.user_groups.all()


def test_sso_skips_the_local_second_factor_but_password_does_not(
    make_user: Any, idp: FakeIdP, oidc: None, admin_client: Any
) -> None:
    make_user("ana@example.test")
    row = SignInSettings.load()
    row.require_two_factor = True
    row.save()
    assert (
        APIClient()
        .post("/api/iam/login/", {"email": "ana@example.test", "password": PASSWORD}, format="json")
        .data["two_factor"]
        == "enroll"
    )
    query = _start()
    idp.claims = _claims(query)
    assert "token" in _finish(query).data


def test_password_sign_in_for_administrators_only(make_user: Any, admin_client: Any, admin_user: Any) -> None:
    make_user("ana@example.test")
    # Not without SSO: nobody else could sign in.
    refused = admin_client.patch(
        "/api/iam/sign-in-settings/", {"password_sign_in": "administrators"}, format="json"
    )
    assert refused.status_code == 400 and "password_sign_in" in refused.data
    SignInSettings.load()
    SignInSettings.objects.update(oidc_enabled=True, password_sign_in="administrators")
    login = APIClient().post(
        "/api/iam/login/", {"email": "ana@example.test", "password": PASSWORD}, format="json"
    )
    assert login.status_code == 403
    admin = APIClient().post(
        "/api/iam/login/", {"email": admin_user.email, "password": PASSWORD}, format="json"
    )
    assert admin.status_code == 200


def test_sign_in_settings_are_for_administrators(make_user: Any, client_for: Any) -> None:
    client = client_for(make_user())
    assert client.get("/api/iam/sign-in-settings/").status_code == 403
    assert (
        client.patch("/api/iam/sign-in-settings/", {"require_two_factor": True}, format="json").status_code
        == 403
    )


def test_settings_validation(admin_client: Any) -> None:
    res = admin_client.patch("/api/iam/sign-in-settings/", {"oidc_enabled": True}, format="json")
    assert set(res.data) >= {"oidc_issuer", "oidc_client_id", "oidc_client_secret"}
    res = admin_client.patch(
        "/api/iam/sign-in-settings/",
        {
            "saml_enabled": True,
            "saml_idp_entity_id": "x",
            "saml_idp_sso_url": "https://idp.example.test/sso",
            "saml_idp_certificate": "nope",
        },
        format="json",
    )
    assert "saml_idp_certificate" in res.data


# --- SAML -----------------------------------------------------------------------------------------------

SAML_IDP = "https://idp.example.test/saml"


def _cert(key: rsa.RSAPrivateKey) -> str:
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test IdP")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode()


class SamlIdP:
    def __init__(self) -> None:
        self.key = _key()
        self.cert = _cert(self.key)

    def response(
        self,
        request_id: str,
        *,
        email: str = "ana@example.test",
        audience: str | None = None,
        recipient: str | None = None,
        issuer: str = SAML_IDP,
        minutes: int = 5,
        sign: bool = True,
        signer: SamlIdP | None = None,
        tamper: bool = False,
        assertion_id: str = "_a1",
    ) -> str:
        now = datetime.now(UTC)
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        until = (now + timedelta(minutes=minutes)).strftime(fmt)
        before = (now - timedelta(minutes=1)).strftime(fmt)
        assertion = etree.fromstring(
            f'<saml:Assertion xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="{assertion_id}" '
            f'Version="2.0" IssueInstant="{now.strftime(fmt)}">'
            f"<saml:Issuer>{issuer}</saml:Issuer>"
            "<saml:Subject>"
            f'<saml:NameID Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress">{email}</saml:NameID>'  # noqa: E501
            '<saml:SubjectConfirmation Method="urn:oasis:names:tc:SAML:2.0:cm:bearer">'
            f'<saml:SubjectConfirmationData InResponseTo="{request_id}" '
            f'Recipient="{recipient or sso.saml_acs_url()}" NotOnOrAfter="{until}"/>'
            "</saml:SubjectConfirmation></saml:Subject>"
            f'<saml:Conditions NotBefore="{before}" NotOnOrAfter="{until}">'
            f"<saml:AudienceRestriction><saml:Audience>{audience or sso.saml_entity_id()}</saml:Audience>"
            "</saml:AudienceRestriction></saml:Conditions>"
            "</saml:Assertion>".encode()
        )
        if sign:
            who = signer or self
            assertion = XMLSigner(
                signature_algorithm="rsa-sha256",
                digest_algorithm="sha256",
                c14n_algorithm="http://www.w3.org/2001/10/xml-exc-c14n#",
            ).sign(assertion, key=who.key, cert=who.cert)
        if tamper:
            assertion.find(".//{urn:oasis:names:tc:SAML:2.0:assertion}NameID").text = "boss@example.test"
        response = etree.fromstring(
            '<samlp:Response xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" ID="_r1" Version="2.0" '
            f'IssueInstant="{now.strftime(fmt)}" Destination="{sso.saml_acs_url()}" InResponseTo="{request_id}">'  # noqa: E501
            '<samlp:Status><samlp:StatusCode Value="urn:oasis:names:tc:SAML:2.0:status:Success"/></samlp:Status>'  # noqa: E501
            "</samlp:Response>".encode()
        )
        response.append(assertion)
        return base64.b64encode(etree.tostring(response)).decode()


@pytest.fixture
def saml_idp(admin_client: Any) -> SamlIdP:
    idp = SamlIdP()
    res = admin_client.patch(
        "/api/iam/sign-in-settings/",
        {
            "saml_enabled": True,
            "saml_label": "Company SAML",
            "saml_idp_entity_id": SAML_IDP,
            "saml_idp_sso_url": f"{SAML_IDP}/sso",
            "saml_idp_certificate": idp.cert,
        },
        format="json",
    )
    assert res.status_code == 200, res.content
    return idp


def _saml_start() -> tuple[str, str]:
    url = APIClient().post("/api/iam/sso/saml/start/", {"next": "/risk"}, format="json").data["url"]
    query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    request = zlib.decompress(base64.b64decode(query["SAMLRequest"]), -15)
    request_id = etree.fromstring(request).get("ID")
    return request_id, query["RelayState"]


def _acs(saml_response: str, relay: str) -> Any:
    return APIClient().post("/api/iam/sso/saml/acs/", {"SAMLResponse": saml_response, "RelayState": relay})


def test_saml_valid_sign_in(make_user: Any, saml_idp: SamlIdP) -> None:
    make_user("ana@example.test")
    request_id, relay = _saml_start()
    res = _acs(saml_idp.response(request_id), relay)
    assert res.status_code == 303
    target = urlsplit(res["Location"])
    assert target.path == "/sso/complete", res["Location"]
    assert target.path == "/sso/complete"
    code = parse_qs(target.query)["code"][0]
    exchanged = APIClient().post("/api/iam/sso/exchange/", {"code": code}, format="json")
    assert exchanged.status_code == 200 and exchanged.data["token"] and exchanged.data["next"] == "/risk"
    # The code is single use.
    assert APIClient().post("/api/iam/sso/exchange/", {"code": code}, format="json").status_code == 400


@pytest.mark.parametrize(
    "case",
    [
        "unsigned",
        "tampered",
        "expired",
        "foreign_signer",
        "wrong_audience",
        "wrong_recipient",
        "wrong_request",
        "wrong_issuer",
    ],
)
def test_saml_refusals(make_user: Any, saml_idp: SamlIdP, case: str) -> None:
    make_user("ana@example.test")
    make_user("boss@example.test")
    request_id, relay = _saml_start()
    kwargs: dict[str, Any] = {
        "unsigned": {"sign": False},
        "tampered": {"tamper": True},
        "expired": {"minutes": -10},
        "foreign_signer": {"signer": SamlIdP()},
        "wrong_audience": {"audience": "https://other-sp.example/"},
        "wrong_recipient": {"recipient": "https://other-sp.example/acs"},
        "wrong_issuer": {"issuer": "https://evil.example"},
    }.get(case, {})
    answered = "_not-our-request" if case == "wrong_request" else request_id
    res = _acs(saml_idp.response(answered, **kwargs), relay)
    assert res.status_code == 303
    assert urlsplit(res["Location"]).path == "/login", case
    reason = parse_qs(urlsplit(res["Location"]).query)["sso_error"][0]
    if case in {"unsigned", "tampered", "foreign_signer"}:
        assert "signature" in reason, reason
    if case == "expired":
        assert "expired" in reason, reason


def test_saml_replay_is_refused(make_user: Any, saml_idp: SamlIdP) -> None:
    make_user("ana@example.test")
    request_id, relay = _saml_start()
    first = saml_idp.response(request_id)
    assert urlsplit(_acs(first, relay)["Location"]).path == "/sso/complete"
    # Same assertion again, with a fresh relay state for the same request id.
    _, _relay2 = _saml_start()
    request_id2, relay3 = _saml_start()
    again = _acs(saml_idp.response(request_id2, assertion_id="_a1"), relay3)
    assert urlsplit(again["Location"]).path == "/login"


def test_saml_metadata() -> None:
    res = APIClient().get("/api/iam/sso/saml/metadata/")
    assert res.status_code == 200 and b"AssertionConsumerService" in res.content
    assert sso.saml_acs_url().encode() in res.content
