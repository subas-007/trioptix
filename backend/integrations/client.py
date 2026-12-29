"""Run one request for a connection and explain what happened (release 2, request 4).

The request always runs from the Trioptix server, never from the browser. Guards:
- only http(s); the host must not resolve to loopback, link-local, private or reserved addresses
  unless INTEGRATIONS_ALLOW_PRIVATE_NETWORKS is on (and cloud metadata addresses are never allowed);
- P3-3: the connection itself is made only to an address the guard allows, resolved and checked
  at connect time (guarded_transport), so a name that changes its answer between the check and the
  request (DNS rebinding) cannot reach an internal address, not even with a blind request;
- the address actually connected to is checked again after the response;
- no redirects are followed; a timeout and a response size cap apply.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import socket
import ssl
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpcore
import httpx
from django.conf import settings

from integrations.crypto import mask
from integrations.models import Connection

SECRET_HEADERS = {"authorization", "proxy-authorization", "cookie", "x-api-key", "api-key"}
METADATA = {ipaddress.ip_address("169.254.169.254"), ipaddress.ip_address("fd00:ec2::254")}
USER_AGENT = "Trioptix-Integrations/1"


@dataclass
class Diagnostic:
    level: str  # "error" | "warning" | "info" | "ok"
    code: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"level": self.level, "code": self.code, "message": self.message}


@dataclass
class Outcome:
    ok: bool = False
    status: int | None = None
    latency_ms: int | None = None
    request: dict[str, Any] = field(default_factory=dict)
    response_headers: dict[str, str] = field(default_factory=dict)
    body_text: str = ""
    data: Any = None
    is_json: bool = False
    truncated: bool = False
    diagnostics: list[Diagnostic] = field(default_factory=list)

    def add(self, level: str, code: str, message: str) -> None:
        self.diagnostics.append(Diagnostic(level, code, message))


class Blocked(Exception):
    pass


def _ip_allowed(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip in METADATA:
        return False
    # is_global also leaves out shared address space (100.64.0.0/10, carrier-grade NAT), which
    # is_private does not cover.
    public = ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )
    return public or bool(settings.INTEGRATIONS_ALLOW_PRIVATE_NETWORKS)


class _GuardedBackend(httpcore.SyncBackend):
    """Resolves the host when connecting, refuses if any address is internal, connects to a checked one."""

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.NetworkStream:
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise httpcore.ConnectError(str(exc)) from exc
        addresses = list(dict.fromkeys(str(info[4][0]) for info in infos))
        if not addresses or not all(_ip_allowed(ipaddress.ip_address(a)) for a in addresses):
            raise httpcore.ConnectError(f"{host} resolves to an internal address: not connected.")
        last: Exception | None = None
        for address in addresses:
            try:
                return super().connect_tcp(address, port, timeout, local_address, socket_options)
            except httpcore.ConnectError as exc:
                last = exc
        raise last or httpcore.ConnectError(f"{host} could not be reached.")


def guarded_transport(verify: bool = True) -> httpx.HTTPTransport:
    """The transport every outbound request uses (hub, webhooks, tickets, single sign-on).

    No proxy from the environment: a proxy would make the connect-time check meaningless.
    TLS still checks the certificate against the host name, not the address.
    """
    transport = httpx.HTTPTransport(verify=verify, trust_env=False)
    transport._pool._network_backend = _GuardedBackend()  # type: ignore[attr-defined]
    return transport


def check_url(url: str) -> str:
    """The host, once its scheme and every address it resolves to are allowed. Raises Blocked."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise Blocked("Only http:// and https:// URLs with a host name are allowed.")
    host = parts.hostname
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise LookupError(str(exc)) from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not _ip_allowed(ip):
            raise Blocked(
                f"{host} resolves to {ip}, an internal address. Internal tools can be allowed by the "
                "server's administrator with INTEGRATIONS_ALLOW_PRIVATE_NETWORKS=True."
            )
    return host


def _headers(
    conn: Connection, secrets: dict[str, Any], overrides: dict[str, Any]
) -> tuple[dict[str, str], dict[str, str]]:
    """The headers to send, and the same with secrets masked for display."""
    send: dict[str, str] = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    shown: dict[str, str] = dict(send)
    for h in conn.headers or []:
        name, value = str(h.get("name", "")).strip(), str(h.get("value", ""))
        if not name:
            continue
        if h.get("secret"):
            value = str(secrets.get(f"header:{name}", ""))
            send[name], shown[name] = value, mask(value)
        else:
            send[name] = shown[name] = value
    auth = conn.auth_type
    cfg = conn.auth_config or {}
    if auth == Connection.Auth.BEARER:
        token = str(secrets.get("token", ""))
        send["Authorization"], shown["Authorization"] = f"Bearer {token}", f"Bearer {mask(token)}"
    elif auth == Connection.Auth.API_KEY:
        name = str(cfg.get("header_name") or "X-API-Key")
        key = str(secrets.get("api_key", ""))
        send[name], shown[name] = key, mask(key)
    elif auth == Connection.Auth.BASIC:
        user, password = str(cfg.get("username", "")), str(secrets.get("password", ""))
        raw = base64.b64encode(f"{user}:{password}".encode()).decode()
        send["Authorization"], shown["Authorization"] = f"Basic {raw}", f"Basic {user}:{mask(password)}"
    elif auth == Connection.Auth.OAUTH2:
        token = overrides.get("_oauth_token", "")
        send["Authorization"], shown["Authorization"] = f"Bearer {token}", f"Bearer {mask(token)}"
    return send, shown


def _peer_allowed(response: httpx.Response) -> bool:
    stream = response.extensions.get("network_stream")
    addr = stream.get_extra_info("server_addr") if stream is not None else None
    if not addr:
        return True  # nothing to check (e.g. a test transport)
    try:
        return _ip_allowed(ipaddress.ip_address(addr[0]))
    except ValueError:
        return False


def _client(conn: Connection, transport: httpx.BaseTransport | None) -> httpx.Client:
    return httpx.Client(
        verify=conn.verify_tls,
        timeout=httpx.Timeout(settings.INTEGRATIONS_TIMEOUT_SECONDS),
        follow_redirects=False,
        transport=transport or guarded_transport(conn.verify_tls),
    )


def _oauth_token(conn: Connection, secrets: dict[str, Any], out: Outcome, transport: Any) -> str | None:
    cfg = conn.auth_config or {}
    token_url = str(cfg.get("token_url", ""))
    if not token_url:
        out.add("error", "oauth_config", "OAuth 2.0 needs a token URL.")
        return None
    try:
        check_url(token_url)
    except Blocked as exc:
        out.add("error", "blocked", f"Token URL: {exc}")
        return None
    except LookupError:
        out.add(
            "error", "dns", f"The token URL's host could not be resolved: {urlsplit(token_url).hostname}."
        )
        return None
    data = {"grant_type": "client_credentials", "client_id": str(cfg.get("client_id", ""))}
    if cfg.get("scope"):
        data["scope"] = str(cfg["scope"])
    secret = str(secrets.get("client_secret", ""))
    try:
        with _client(conn, transport) as client:
            res = client.post(token_url, data=data, auth=(data["client_id"], secret))
    except httpx.HTTPError as exc:
        out.add("error", "oauth_token", f"The token request failed: {type(exc).__name__}.")
        return None
    if res.status_code != 200:
        out.add(
            "error",
            "oauth_token",
            f"The token endpoint answered {res.status_code}. Check the client ID, secret and scope.",
        )
        return None
    try:
        token = res.json().get("access_token")
    except ValueError, AttributeError:
        token = None
    if not token:
        out.add("error", "oauth_token", "The token endpoint's answer has no access_token.")
        return None
    out.add("ok", "oauth_token", "OAuth 2.0 access token obtained.")
    return str(token)


def run(conn: Connection, *, secrets: dict[str, Any] | None = None, transport: Any = None) -> Outcome:
    """One request as configured. Never raises for network problems: they become diagnostics."""
    out = Outcome()
    secrets = conn.secrets if secrets is None else secrets
    overrides: dict[str, Any] = {}
    out.add(
        "info",
        "server_side",
        "Requests run from the Trioptix server, so browser CORS rules do not apply here. If the same API "
        "fails only from a web page, that is CORS on the API's side.",
    )
    try:
        check_url(conn.base_url)
    except Blocked as exc:
        out.add("error", "blocked", str(exc))
        return out
    except LookupError:
        out.add(
            "error",
            "dns",
            f"The host name {urlsplit(conn.base_url).hostname} could not be resolved. Check the URL.",
        )
        return out
    if conn.auth_type == Connection.Auth.OAUTH2:
        token = _oauth_token(conn, secrets, out, transport)
        if token is None:
            return out
        overrides["_oauth_token"] = token
    missing = _missing_secret(conn, secrets)
    if missing:
        out.add("warning", "secret_missing", missing)
    send, shown = _headers(conn, secrets, overrides)
    content: bytes | None = None
    if conn.method == Connection.Method.POST and conn.body.strip():
        content = conn.body.encode()
        send.setdefault("Content-Type", "application/json")
        shown.setdefault("Content-Type", "application/json")
    out.request = {"method": conn.method, "url": conn.base_url, "headers": shown}
    limit = settings.INTEGRATIONS_MAX_RESPONSE_KB * 1024
    started = time.perf_counter()
    try:
        with (
            _client(conn, transport) as client,
            client.stream(conn.method, conn.base_url, headers=send, content=content) as res,
        ):
            if not _peer_allowed(res):
                out.add(
                    "error",
                    "blocked",
                    "The server connected to an internal address; the answer was discarded.",
                )
                return out
            chunks: list[bytes] = []
            size = 0
            for chunk in res.iter_bytes():
                size += len(chunk)
                if size > limit:
                    out.truncated = True
                    break
                chunks.append(chunk)
            out.latency_ms = round((time.perf_counter() - started) * 1000)
            out.status = res.status_code
            out.response_headers = {
                k: (mask(v) if k.lower() in SECRET_HEADERS | {"set-cookie"} else v)
                for k, v in res.headers.items()
            }
            raw = b"".join(chunks)
    except httpx.ConnectTimeout:
        out.add(
            "error",
            "timeout",
            f"No connection within {settings.INTEGRATIONS_TIMEOUT_SECONDS} s. "
            "Check the host and port, and that a firewall lets the Trioptix server out.",
        )
        return out
    except httpx.ReadTimeout:
        out.add(
            "error", "timeout", f"Connected, but no answer within {settings.INTEGRATIONS_TIMEOUT_SECONDS} s."
        )
        return out
    except httpx.ConnectError as exc:
        reason = exc.__cause__ or exc
        if isinstance(reason, ssl.SSLError) or "CERTIFICATE" in str(exc).upper() or "SSL" in str(exc).upper():
            out.add(
                "error",
                "tls",
                "The TLS certificate could not be verified. Use a certificate a public CA "
                "signed, or turn TLS verification off only for a trusted internal tool.",
            )
        else:
            out.add("error", "connection", "The connection was refused or reset. Check the host and port.")
        return out
    except httpx.HTTPError as exc:
        out.add("error", "network", f"The request failed: {type(exc).__name__}.")
        return out

    out.body_text = raw.decode("utf-8", errors="replace")
    if out.truncated:
        out.add(
            "warning",
            "too_large",
            f"The answer is larger than {settings.INTEGRATIONS_MAX_RESPONSE_KB} KB; "
            "only the start is shown and nothing can be imported. Ask the API for fewer records per page.",
        )
    _explain_status(out)
    ctype = out.response_headers.get("content-type", "")
    if not out.truncated:
        try:
            out.data = json.loads(out.body_text) if out.body_text.strip() else None
            out.is_json = out.data is not None
        except ValueError:
            out.is_json = False
    if out.body_text and not out.is_json and not out.truncated:
        out.add(
            "error" if out.ok else "info",
            "not_json",
            f"The answer is not JSON (Content-Type: {ctype or 'none'}).",
        )
        out.ok = False
    return out


def _missing_secret(conn: Connection, secrets: dict[str, Any]) -> str:
    need = {
        Connection.Auth.BEARER: ("token", "the bearer token"),
        Connection.Auth.API_KEY: ("api_key", "the API key"),
        Connection.Auth.BASIC: ("password", "the password"),
        Connection.Auth.OAUTH2: ("client_secret", "the client secret"),
    }.get(conn.auth_type)  # type: ignore[call-overload]
    if need and not secrets.get(need[0]):
        return f"No value is saved for {need[1]}; the request goes out without it."
    return ""


def _explain_status(out: Outcome) -> None:
    status = out.status or 0
    headers = out.response_headers
    if 200 <= status < 300:
        out.ok = True
        out.add("ok", "status", f"HTTP {status} in {out.latency_ms} ms.")
    elif 300 <= status < 400:
        out.add(
            "warning",
            "redirect",
            f"HTTP {status}: the API redirects to {headers.get('location', '?')}. "
            "Redirects are not followed; use that URL as the base URL.",
        )
    elif status == 401:
        out.add(
            "error",
            "auth_mismatch",
            "HTTP 401: the API did not accept the credentials. Check the "
            "authentication type, the token or key, and for an API key the header name"
            + (f" (it asks for: {headers['www-authenticate']})." if headers.get("www-authenticate") else "."),
        )
    elif status == 403:
        out.add(
            "error",
            "forbidden",
            "HTTP 403: authenticated, but not allowed. The token may lack a scope "
            "or role, or the API may only allow listed source IP addresses.",
        )
    elif status == 404:
        out.add("error", "not_found", "HTTP 404: nothing at this URL. Check the path and API version.")
    elif status == 405:
        out.add("error", "method", f"HTTP 405: the endpoint does not accept {out.request.get('method')}.")
    elif status == 429:
        retry = headers.get("retry-after")
        out.add(
            "error",
            "rate_limited",
            "HTTP 429: too many requests."
            + (f" Retry after {retry} s." if retry else "")
            + " A longer polling interval avoids this.",
        )
    elif status >= 500:
        out.add(
            "error", "upstream", f"HTTP {status}: the API itself failed. Try again later or ask its owner."
        )
    else:
        out.add("error", "status", f"HTTP {status}.")
