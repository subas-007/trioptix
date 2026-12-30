"""R3-1 exit gate 1–2: two-factor sign-in (docs/14-R3-Plan.md).

The password alone never returns a token once a second factor is set up; a wrong, reused or late
code is refused; a recovery code works once; with the policy on, a user without a second factor
can only enrol. Security keys are exercised with a software authenticator (P-256), so the
library's real checks run.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import time
from typing import Any

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from rest_framework.test import APIClient

from conftest import PASSWORD
from iam import two_factor as tf
from iam.models import RecoveryCode, SecurityKey, SignInSettings, TotpDevice

pytestmark = pytest.mark.django_db

LOGIN = "/api/iam/login/"
VERIFY = "/api/iam/login/verify/"
ORIGIN = "https://localhost:8443"
RP_ID = "localhost"


def _login(email: str, password: str = PASSWORD) -> Any:
    return APIClient().post(LOGIN, {"email": email, "password": password}, format="json")


def _code(secret_b32: str, at: float | None = None) -> str:
    secret = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    return TOTP(secret, 6, SHA1(), 30).generate(int(at if at is not None else time.time())).decode()  # noqa: S303


def _enrol_totp(client: APIClient) -> tuple[str, list[str]]:
    started = client.post("/api/iam/two-factor/totp/")
    assert started.status_code == 200, started.content
    # The page shows it as an image, so it needs the SVG namespace (no namespace: a broken image).
    assert started.data["qr_svg"].startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert started.data["otpauth_uri"].startswith("otpauth://totp/")
    secret = started.data["secret"]
    confirmed = client.post("/api/iam/two-factor/totp/confirm/", {"code": _code(secret)}, format="json")
    assert confirmed.status_code == 200, confirmed.content
    return secret, confirmed.data["recovery_codes"]


@pytest.fixture
def ana(make_user: Any) -> Any:
    return make_user("ana@example.test")


@pytest.fixture
def ana_with_app(ana: Any, client_for: Any) -> tuple[Any, str, list[str]]:
    secret, codes = _enrol_totp(client_for(ana))
    # The code used to confirm is spent; the tests below sign in one step later.
    TotpDevice.objects.filter(user=ana).update(last_step=int(time.time()) // 30 - 2)
    return ana, secret, codes


# --- TOTP ------------------------------------------------------------------------------------------------


def test_without_second_factor_the_password_signs_in(ana: Any) -> None:
    res = _login(ana.email)
    assert res.status_code == 200 and "token" in res.data and "challenge" not in res.data


def test_password_alone_never_returns_a_token(ana_with_app: Any) -> None:
    ana, secret, _ = ana_with_app
    res = _login(ana.email)
    assert res.status_code == 200
    assert "token" not in res.data
    assert res.data["two_factor"] == "verify" and res.data["methods"] == ["totp", "recovery_code"]
    ok = APIClient().post(VERIFY, {"challenge": res.data["challenge"], "code": _code(secret)}, format="json")
    assert ok.status_code == 200 and ok.data["token"]
    # The challenge is single-use.
    again = APIClient().post(
        VERIFY, {"challenge": res.data["challenge"], "code": _code(secret)}, format="json"
    )
    assert again.status_code == 400 and "challenge" in again.data


def test_wrong_reused_and_late_codes_are_refused(ana_with_app: Any) -> None:
    ana, secret, _ = ana_with_app
    challenge = _login(ana.email).data["challenge"]
    bad = APIClient().post(VERIFY, {"challenge": challenge, "code": "000000"}, format="json")
    assert bad.status_code == 400 and "code" in bad.data
    late = _code(secret, time.time() - 120)  # four steps ago: outside the window
    assert APIClient().post(VERIFY, {"challenge": challenge, "code": late}, format="json").status_code == 400
    code = _code(secret)
    assert APIClient().post(VERIFY, {"challenge": challenge, "code": code}, format="json").status_code == 200
    # The same code in a new sign-in: already used.
    challenge = _login(ana.email).data["challenge"]
    assert APIClient().post(VERIFY, {"challenge": challenge, "code": code}, format="json").status_code == 400


def test_too_many_wrong_codes_end_the_challenge(ana_with_app: Any) -> None:
    ana, secret, _ = ana_with_app
    challenge = _login(ana.email).data["challenge"]
    for _ in range(tf.CHALLENGE_ATTEMPTS):
        APIClient().post(VERIFY, {"challenge": challenge, "code": "000000"}, format="json")
    res = APIClient().post(VERIFY, {"challenge": challenge, "code": _code(secret)}, format="json")
    assert res.status_code == 400 and "challenge" in res.data


def test_a_recovery_code_works_once(ana_with_app: Any) -> None:
    ana, _, codes = ana_with_app
    assert len(codes) == 10 and len(set(codes)) == 10
    assert RecoveryCode.objects.filter(user=ana).count() == 10
    assert not RecoveryCode.objects.filter(digest__in=codes).exists()  # only hashes are kept
    challenge = _login(ana.email).data["challenge"]
    ok = APIClient().post(VERIFY, {"challenge": challenge, "recovery_code": codes[0].upper()}, format="json")
    assert ok.status_code == 200
    challenge = _login(ana.email).data["challenge"]
    reused = APIClient().post(VERIFY, {"challenge": challenge, "recovery_code": codes[0]}, format="json")
    assert reused.status_code == 400


def test_removing_the_app_needs_the_password(ana_with_app: Any, client_for: Any) -> None:
    ana, _, _ = ana_with_app
    client = client_for(ana)
    assert client.delete("/api/iam/two-factor/totp/", {"password": "wrong"}, format="json").status_code == 400
    assert (
        client.delete("/api/iam/two-factor/totp/", {"password": PASSWORD}, format="json").status_code == 204
    )
    assert not RecoveryCode.objects.filter(user=ana).exists()
    assert "token" in _login(ana.email).data


def test_status_is_your_own(ana_with_app: Any, make_user: Any, client_for: Any) -> None:
    ana, _, _ = ana_with_app
    mine = client_for(ana).get("/api/iam/two-factor/").data
    assert mine["totp"] is True and mine["recovery_codes_left"] == 10 and mine["required"] is False
    other = client_for(make_user()).get("/api/iam/two-factor/").data
    assert other["totp"] is False and other["recovery_codes_left"] == 0
    assert APIClient().get("/api/iam/two-factor/").status_code == 401


# --- the policy -----------------------------------------------------------------------------------------


def test_with_the_policy_a_user_without_second_factor_can_only_enrol(ana: Any) -> None:
    settings_row = SignInSettings.load()
    settings_row.require_two_factor = True
    settings_row.save()

    res = _login(ana.email)
    assert res.status_code == 200 and "token" not in res.data and res.data["two_factor"] == "enroll"
    challenge = res.data["challenge"]
    # The enrol challenge is not a verify challenge.
    assert (
        APIClient().post(VERIFY, {"challenge": challenge, "code": "123456"}, format="json").status_code == 400
    )
    started = APIClient().post("/api/iam/login/enroll/", {"challenge": challenge}, format="json")
    assert started.status_code == 200
    # Reloading the page shows the same secret, so a QR code already scanned keeps working.
    again = APIClient().post("/api/iam/login/enroll/", {"challenge": challenge}, format="json")
    assert again.data["secret"] == started.data["secret"]
    bad = APIClient().post(
        "/api/iam/login/enroll/confirm/", {"challenge": challenge, "code": "000000"}, format="json"
    )
    assert bad.status_code == 400
    done = APIClient().post(
        "/api/iam/login/enroll/confirm/",
        {"challenge": challenge, "code": _code(started.data["secret"])},
        format="json",
    )
    assert done.status_code == 200 and done.data["token"] and len(done.data["recovery_codes"]) == 10
    # From now on: the second factor is asked for.
    assert _login(ana.email).data["two_factor"] == "verify"

    # The last method cannot be removed while the policy holds.
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {done.data['token']}")
    res = client.delete("/api/iam/two-factor/totp/", {"password": PASSWORD}, format="json")
    assert res.status_code == 400


def test_administrator_reset(ana_with_app: Any, admin_client: Any, client_for: Any, make_user: Any) -> None:
    ana, _, _ = ana_with_app
    url = f"/api/users/{ana.pk}/reset-two-factor/"
    assert client_for(make_user()).post(url).status_code == 403
    assert admin_client.post(url).status_code == 204
    assert not TotpDevice.objects.filter(user=ana).exists()
    assert not RecoveryCode.objects.filter(user=ana).exists()
    assert "token" in _login(ana.email).data


# --- security keys (a software authenticator) --------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class SoftKey:
    """Just enough of a FIDO2 authenticator: 'none' attestation, ES256, user present."""

    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = os.urandom(32)
        self.count = 0

    def _cose(self) -> bytes:
        numbers = self.key.public_key().public_numbers()
        return cbor2.dumps(
            {1: 2, 3: -7, -1: 1, -2: numbers.x.to_bytes(32, "big"), -3: numbers.y.to_bytes(32, "big")}
        )

    def create(self, options: dict[str, Any], origin: str = ORIGIN) -> dict[str, Any]:
        client_data = json.dumps(
            {
                "type": "webauthn.create",
                "challenge": options["challenge"],
                "origin": origin,
                "crossOrigin": False,
            }
        ).encode()
        rp_hash = hashlib.sha256(options["rp"]["id"].encode()).digest()
        auth_data = (
            rp_hash
            + bytes([0x41])
            + struct.pack(">I", self.count)
            + bytes(16)
            + struct.pack(">H", len(self.credential_id))
            + self.credential_id
            + self._cose()
        )
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {
            "id": _b64(self.credential_id),
            "rawId": _b64(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": _b64(client_data),
                "attestationObject": _b64(attestation),
                "transports": ["usb"],
            },
        }

    def get(self, options: dict[str, Any], origin: str = ORIGIN) -> dict[str, Any]:
        self.count += 1
        client_data = json.dumps(
            {
                "type": "webauthn.get",
                "challenge": options["challenge"],
                "origin": origin,
                "crossOrigin": False,
            }
        ).encode()
        auth_data = (
            hashlib.sha256(options["rpId"].encode()).digest() + bytes([0x01]) + struct.pack(">I", self.count)
        )
        signature = self.key.sign(auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        return {
            "id": _b64(self.credential_id),
            "rawId": _b64(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": _b64(client_data),
                "authenticatorData": _b64(auth_data),
                "signature": _b64(signature),
                "userHandle": None,
            },
        }


def _register(client: APIClient, key: SoftKey, name: str = "My key") -> Any:
    options = client.post("/api/iam/two-factor/security-keys/options/").data["options"]
    assert options["rp"]["id"] == RP_ID
    return client.post(
        "/api/iam/two-factor/security-keys/", {"name": name, "credential": key.create(options)}, format="json"
    )


def test_security_key_registers_and_signs_in(ana: Any, client_for: Any) -> None:
    key = SoftKey()
    res = _register(client_for(ana), key)
    assert res.status_code == 201, res.content
    assert len(res.data["recovery_codes"]) == 10  # the first second factor brings codes
    assert SecurityKey.objects.get(user=ana).name == "My key"

    login = _login(ana.email).data
    assert login["two_factor"] == "verify" and "security_key" in login["methods"]
    options = (
        APIClient()
        .post("/api/iam/login/security-key/options/", {"challenge": login["challenge"]}, format="json")
        .data["options"]
    )
    ok = APIClient().post(
        VERIFY, {"challenge": login["challenge"], "credential": key.get(options)}, format="json"
    )
    assert ok.status_code == 200 and ok.data["token"]
    assert SecurityKey.objects.get(user=ana).sign_count == 1


def test_security_key_checks_origin_challenge_and_owner(ana: Any, make_user: Any, client_for: Any) -> None:
    key = SoftKey()
    assert _register(client_for(ana), key).status_code == 201
    # Registration from another site is refused.
    other = SoftKey()
    client = client_for(ana)
    options = client.post("/api/iam/two-factor/security-keys/options/").data["options"]
    bad = client.post(
        "/api/iam/two-factor/security-keys/",
        {"name": "Phish", "credential": other.create(options, origin="https://evil.example")},
        format="json",
    )
    assert bad.status_code == 400

    login = _login(ana.email).data
    options = (
        APIClient()
        .post("/api/iam/login/security-key/options/", {"challenge": login["challenge"]}, format="json")
        .data["options"]
    )
    # Signed for another origin, or for another challenge: refused.
    wrong_origin = key.get(options, origin="https://evil.example")
    assert (
        APIClient()
        .post(VERIFY, {"challenge": login["challenge"], "credential": wrong_origin}, format="json")
        .status_code
        == 400
    )
    stale = key.get({**options, "challenge": _b64(os.urandom(32))})
    assert (
        APIClient()
        .post(VERIFY, {"challenge": login["challenge"], "credential": stale}, format="json")
        .status_code
        == 400
    )

    # Someone else's key does not sign in for ana.
    bob = make_user("bob@example.test")
    bob_key = SoftKey()
    assert _register(client_for(bob), bob_key).status_code == 201
    login = _login(ana.email).data
    options = (
        APIClient()
        .post("/api/iam/login/security-key/options/", {"challenge": login["challenge"]}, format="json")
        .data["options"]
    )
    assert (
        APIClient()
        .post(VERIFY, {"challenge": login["challenge"], "credential": bob_key.get(options)}, format="json")
        .status_code
        == 400
    )

    # Removing needs the password, and only your own key.
    mine = SecurityKey.objects.get(user=ana)
    assert (
        client_for(bob)
        .delete(f"/api/iam/two-factor/security-keys/{mine.pk}/", {"password": PASSWORD}, format="json")
        .status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/iam/two-factor/security-keys/{mine.pk}/", {"password": PASSWORD}, format="json"
        ).status_code
        == 204
    )
