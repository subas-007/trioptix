"""P2-4: time the API on a large data set (manage.py seed_load) and check the targets.

    uv run --no-project --with httpx python scripts/load_test.py --base https://localhost:9443 \
        --email admin@example.test --password ... [--runs 10] [--concurrency 4] [--insecure]

Signs in as an administrator (who sees every record), then calls each endpoint `--runs` times,
`--concurrency` at a time, and prints p50 / p95 / max per endpoint. Targets: a list page under 1 s
at p95, an export under 10 s at p95. Exits 1 if any target is missed. Writes nothing.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import statistics
import sys
import time
from datetime import date, timedelta

import httpx

LIST = 1.0
EXPORT = 10.0


def endpoints(client: httpx.Client) -> list[tuple[str, str, float]]:
    """(label, path, target seconds), with the ids the detail calls need read from the data."""

    # The load data lives in the "Load – Domain N" domains; its records carry plain names.
    domains = client.get("/api/folders/", params={"limit": 1, "search": "Load", "content_type": "DO"})
    domains.raise_for_status()
    found = domains.json()["results"]
    if not found:
        sys.exit("No load data: run `manage.py seed_load` first.")
    domain = str(found[0]["id"])

    def first(path: str) -> str:
        response = client.get(path, params={"limit": 1, "folder": domain})
        response.raise_for_status()
        results = response.json()["results"]
        if not results:
            sys.exit(f"No load data behind {path}: run `manage.py seed_load` first.")
        return str(results[0]["id"])

    audit = first("/api/compliance-assessments/")
    assessment = first("/api/risk-assessments/")
    rows: list[tuple[str, str, float]] = [
        ("applied controls, first page", "/api/applied-controls/?limit=25", LIST),
        (
            "applied controls, sorted by name, page 200",
            "/api/applied-controls/?limit=25&offset=5000&ordering=name",
            LIST,
        ),
        ("applied controls, searched", "/api/applied-controls/?limit=25&search=Control%2077", LIST),
        ("applied controls, overdue filter", "/api/applied-controls/?limit=25&status=in_progress", LIST),
        ("assets", "/api/assets/?limit=25", LIST),
        ("evidence", "/api/evidences/?limit=25", LIST),
        ("audits", "/api/compliance-assessments/?limit=25", LIST),
        ("an audit", f"/api/compliance-assessments/{audit}/", LIST),
        (
            "an audit's requirements",
            f"/api/requirement-assessments/?compliance_assessment={audit}&limit=50",
            LIST,
        ),
        ("risk scenarios", "/api/risk-scenarios/?limit=25", LIST),
        ("a risk assessment", f"/api/risk-assessments/{assessment}/", LIST),
        ("users", "/api/users/?limit=25", LIST),
        ("dashboard", "/api/analytics/overview/", LIST),
        ("executive overview", "/api/analytics/executive/", LIST),
        (
            "calendar, a year",
            f"/api/calendar/?start={date.today()}&end={date.today() + timedelta(days=365)}",
            LIST,
        ),
        ("export: every applied control (CSV)", "/api/applied-controls/export/csv/", EXPORT),
        ("export: every evidence record (CSV)", "/api/evidences/export/csv/", EXPORT),
        ("export: an audit (CSV)", f"/api/compliance-assessments/{audit}/export/csv/", EXPORT),
        ("export: an audit (XLSX)", f"/api/compliance-assessments/{audit}/export/xlsx/", EXPORT),
        (
            "export: a risk assessment's scenarios (CSV)",
            f"/api/risk-assessments/{assessment}/export/csv/",
            EXPORT,
        ),
    ]
    return rows


def timed(client: httpx.Client, path: str) -> float:
    started = time.perf_counter()
    response = client.get(path)
    took = time.perf_counter() - started
    if response.status_code != 200:
        raise RuntimeError(f"{path}: HTTP {response.status_code} {response.text[:200]}")
    return took


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base", default="https://localhost:8443")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--insecure", action="store_true", help="accept a local (tls internal) certificate")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base, verify=not args.insecure, timeout=120) as client:
        login = client.post("/api/iam/login/", json={"email": args.email, "password": args.password})
        if login.status_code != 200 or "token" not in login.json():
            sys.exit(
                f"Sign-in failed (HTTP {login.status_code}): an administrator without two-step sign-in is needed."
            )
        client.headers["Authorization"] = f"Token {login.json()['token']}"
        rows = endpoints(client)
        # Warm up at the same concurrency, so every worker process has paid for its imports (one
        # call at a time would warm only the worker the connection lands on).
        with concurrent.futures.ThreadPoolExecutor(args.concurrency) as pool:
            for _, path, _ in rows:
                list(pool.map(timed, [client] * args.concurrency, [path] * args.concurrency))

        missed = 0
        print(f"{'endpoint':46} {'p50':>7} {'p95':>7} {'max':>7}  target")
        for label, path, target in rows:
            with concurrent.futures.ThreadPoolExecutor(args.concurrency) as pool:
                times = list(pool.map(timed, [client] * args.runs, [path] * args.runs))
            p50, p95 = statistics.median(times), percentile(times, 95)
            ok = p95 < target
            missed += not ok
            print(
                f"{label:46} {p50:7.3f} {p95:7.3f} {max(times):7.3f}  < {target:g} s {'ok' if ok else 'MISSED'}"
            )
        token = client.headers.pop("Authorization")
        client.post("/api/iam/logout/", headers={"Authorization": token})
    print(
        f"\n{len(rows) - missed} of {len(rows)} within target ({args.runs} runs each, {args.concurrency} at a time)."
    )
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
