"""Two-factor sign-in (R3-1): authenticator apps (TOTP), recovery codes, security keys (WebAuthn).

The password step never returns a token when a second factor is due: it returns a *challenge*, a
random single-use value kept (hashed) in the cache for five minutes, bound to one user and one
purpose, with a small number of attempts. Only the second step turns it into a token.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import secrets
import time
from typing import Any
from urllib.parse import quote, urlsplit

import segno
import webauthn
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from iam.models import RecoveryCode, SecurityKey, SignInSettings, TotpDevice, User
from integrations.crypto import seal, unseal

STEP_SECONDS = 30
DIGITS = 6
CHALLENGE_SECONDS = 5 * 60
CHALLENGE_ATTEMPTS = 5
RECOVERY_CODES = 10

VERIFY = "verify"  # a second factor is set up: prove it
ENROLL = "enroll"  # two-factor sign-in is required and none is set up: set one up first


# --- challenges -----------------------------------------------------------------------------------


def _key(challenge: str) -> str:
    return "2fa-challenge:" + hashlib.sha256(challenge.encode()).hexdigest()


def new_challenge(user: User, purpose: str) -> str:
    challenge = secrets.token_urlsafe(32)
    cache.set(
        _key(challenge),
        {"user": str(user.pk), "purpose": purpose, "attempts": 0, "webauthn": ""},
        timeout=CHALLENGE_SECONDS,
    )
    return challenge


def read_challenge(challenge: str, purpose: str) -> tuple[User, dict[str, Any]] | None:
    """The challenge's user and state, or None if it is unknown, expired, used up or for another step."""
    if not isinstance(challenge, str) or not challenge:
        return None
    state = cache.get(_key(challenge))
    if not isinstance(state, dict) or state.get("purpose") != purpose:
        return None
    user = User.objects.filter(pk=state["user"], is_active=True).first()
    return (user, state) if user is not None else None


def save_challenge(challenge: str, state: dict[str, Any]) -> None:
    cache.set(_key(challenge), state, timeout=CHALLENGE_SECONDS)


def failed_attempt(challenge: str, state: dict[str, Any]) -> None:
    """Count a wrong answer; after CHALLENGE_ATTEMPTS the challenge is gone and sign-in restarts."""
    state["attempts"] = int(state.get("attempts", 0)) + 1
    if state["attempts"] >= CHALLENGE_ATTEMPTS:
        cache.delete(_key(challenge))
    else:
        save_challenge(challenge, state)


def spend_challenge(challenge: str) -> None:
    cache.delete(_key(challenge))


# --- what a user has --------------------------------------------------------------------------------


def has_totp(user: User) -> bool:
    return TotpDevice.objects.filter(user=user, confirmed_at__isnull=False).exists()


def has_second_factor(user: User) -> bool:
    return has_totp(user) or SecurityKey.objects.filter(user=user).exists()


def methods(user: User) -> list[str]:
    found = []
    if has_totp(user):
        found.append("totp")
    if SecurityKey.objects.filter(user=user).exists():
        found.append("security_key")
    if RecoveryCode.objects.filter(user=user, used_at__isnull=True).exists():
        found.append("recovery_code")
    return found


def required() -> bool:
    return SignInSettings.load().require_two_factor


def step_after_password(user: User) -> str | None:
    """What the password step leads to: a second factor (VERIFY), enrolment (ENROLL) or a token (None)."""
    if has_second_factor(user):
        return VERIFY
    if required():
        return ENROLL
    return None


# --- TOTP ---------------------------------------------------------------------------------------------


def _totp(secret: bytes) -> TOTP:
    return TOTP(secret, DIGITS, SHA1(), STEP_SECONDS, enforce_key_length=True)  # noqa: S303  # nosec B303 - HMAC-SHA1 is RFC 6238's default; apps expect it


def start_totp(user: User, *, reuse: bool = False) -> dict[str, str]:
    """An unconfirmed authenticator for `user`: a new secret, or with `reuse` the one not yet
    confirmed (so reloading the enrolment page keeps the QR code already scanned)."""
    if TotpDevice.objects.filter(user=user, confirmed_at__isnull=False).exists():
        raise ValueError("An authenticator app is already set up.")
    pending = TotpDevice.objects.filter(user=user, confirmed_at__isnull=True).first()
    secret = _secret(pending) if (reuse and pending is not None) else None
    if secret is None:
        secret = secrets.token_bytes(20)
        TotpDevice.objects.filter(user=user).delete()
        TotpDevice.objects.create(
            user=user, secret_sealed=seal({"secret": base64.b64encode(secret).decode()})
        )
    text = base64.b32encode(secret).decode().rstrip("=")
    issuer = settings.PRODUCT_NAME
    uri = (
        f"otpauth://totp/{quote(issuer)}:{quote(user.email)}"
        f"?secret={text}&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"
    )
    return {"secret": text, "otpauth_uri": uri, "qr_svg": _qr_svg(uri)}


def _qr_svg(uri: str) -> str:
    """A standalone SVG: the page shows it as an image, which a browser draws only with the SVG
    namespace (svg_inline leaves it out, for SVG pasted into HTML)."""
    out = io.BytesIO()
    segno.make(uri, error="m").save(out, kind="svg", scale=4, xmldecl=False, nl=False)
    return out.getvalue().decode()


def _secret(device: TotpDevice) -> bytes | None:
    raw = unseal(device.secret_sealed).get("secret")
    return base64.b64decode(raw) if isinstance(raw, str) else None


def check_totp(user: User, code: str, *, confirmed: bool = True) -> bool:
    """A code from the user's app, within one step either side, never one already used."""
    code = "".join(ch for ch in str(code) if ch.isdigit())
    if len(code) != DIGITS:
        return False
    with transaction.atomic():
        device = (
            TotpDevice.objects.select_for_update()
            .filter(user=user, confirmed_at__isnull=not confirmed)
            .first()
        )
        if device is None:
            return False
        secret = _secret(device)
        if secret is None:  # the sealing key changed: the app has to be set up again
            return False
        now = int(time.time())
        totp = _totp(secret)
        for drift in (0, -1, 1):
            step = now // STEP_SECONDS + drift
            if step <= device.last_step:
                continue
            try:
                totp.verify(code.encode(), step * STEP_SECONDS)
            except InvalidToken:
                continue
            device.last_step = step
            fields = ["last_step"]
            if not confirmed:
                device.confirmed_at = timezone.now()
                fields.append("confirmed_at")
            device.save(update_fields=fields)
            return True
    return False


# --- recovery codes ----------------------------------------------------------------------------------


def _normalise(code: str) -> str:
    return "".join(ch for ch in str(code).lower() if ch.isalnum())


def _digest(code: str) -> str:
    return hashlib.sha256(_normalise(code).encode()).hexdigest()


def new_recovery_codes(user: User) -> list[str]:
    """Ten fresh codes, replacing any left. Shown once."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = ["".join(secrets.choice(alphabet) for _ in range(10)) for _ in range(RECOVERY_CODES)]
    codes = [f"{c[:5]}-{c[5:]}" for c in codes]
    with transaction.atomic():
        RecoveryCode.objects.filter(user=user).delete()
        RecoveryCode.objects.bulk_create(RecoveryCode(user=user, digest=_digest(c)) for c in codes)
    return codes


def use_recovery_code(user: User, code: str) -> bool:
    if not _normalise(code):
        return False
    return bool(
        RecoveryCode.objects.filter(user=user, digest=_digest(code), used_at__isnull=True).update(
            used_at=timezone.now()
        )
    )


# --- security keys (WebAuthn) ---------------------------------------------------------------------


def _relying_party() -> tuple[str, str]:
    parts = urlsplit(settings.APP_URL)
    return parts.hostname or "localhost", f"{parts.scheme}://{parts.netloc}"


def registration_options(user: User) -> tuple[dict[str, Any], str]:
    """Options for navigator.credentials.create, and the challenge to keep for the answer."""
    rp_id, _ = _relying_party()
    options = webauthn.generate_registration_options(
        rp_id=rp_id,
        rp_name=settings.PRODUCT_NAME,
        user_name=user.email,
        user_id=user.pk.bytes,
        user_display_name=f"{user.first_name} {user.last_name}".strip() or user.email,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.DISCOURAGED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(k.credential_id))
            for k in SecurityKey.objects.filter(user=user)
        ],
    )
    return json.loads(webauthn.options_to_json(options)), bytes_to_base64url(options.challenge)


def register_key(user: User, name: str, credential: Any, challenge: str) -> SecurityKey:
    rp_id, origin = _relying_party()
    try:
        verified = webauthn.verify_registration_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
        )
    except (InvalidRegistrationResponse, ValueError, KeyError, TypeError) as exc:
        raise ValueError("The security key could not be registered.") from exc
    credential_id = bytes_to_base64url(verified.credential_id)
    if SecurityKey.objects.filter(credential_id=credential_id).exists():
        raise ValueError("This security key is already registered.")
    transports = credential.get("response", {}).get("transports", []) if isinstance(credential, dict) else []
    return SecurityKey.objects.create(
        user=user,
        name=name,
        credential_id=credential_id,
        public_key=bytes_to_base64url(verified.credential_public_key),
        sign_count=verified.sign_count,
        transports=[t for t in transports if isinstance(t, str)][:6],
    )


def authentication_options(user: User) -> tuple[dict[str, Any], str]:
    rp_id, _ = _relying_party()
    options = webauthn.generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(k.credential_id))
            for k in SecurityKey.objects.filter(user=user)
        ],
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    return json.loads(webauthn.options_to_json(options)), bytes_to_base64url(options.challenge)


def check_key(user: User, credential: Any, challenge: str) -> bool:
    if not challenge or not isinstance(credential, dict):
        return False
    key = SecurityKey.objects.filter(user=user, credential_id=str(credential.get("id", ""))).first()
    if key is None:
        return False
    rp_id, origin = _relying_party()
    try:
        verified = webauthn.verify_authentication_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64url_to_bytes(key.public_key),
            credential_current_sign_count=key.sign_count,
        )
    except InvalidAuthenticationResponse, ValueError, KeyError, TypeError:
        return False
    SecurityKey.objects.filter(pk=key.pk).update(
        sign_count=verified.new_sign_count, last_used_at=timezone.now()
    )
    return True


# --- removal ---------------------------------------------------------------------------------------


def reset(user: User) -> None:
    """Remove every second factor of `user` (an administrator's reset, or the user's own)."""
    with transaction.atomic():
        TotpDevice.objects.filter(user=user).delete()
        SecurityKey.objects.filter(user=user).delete()
        RecoveryCode.objects.filter(user=user).delete()
