"""UAT-RPT-01/02 pin: each demo persona's analytics on the seeded demo (docs/09 §E2E/UAT).

The fixture keeps every count and name the dashboard shows, without ids, dates or colours, so it
holds on any day. The UAT run (frontend/uat/13-analytics.spec.ts) reads the same file and checks
the dashboard against it. To regenerate after a deliberate seed change:
`UPDATE_ANALYTICS_FIXTURE=1 pytest core/tests/test_seed_analytics.py`, then review the diff.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from core import demo
from core.analytics import overview
from iam.models import User

pytestmark = pytest.mark.django_db

FIXTURE = Path(__file__).parent / "fixtures" / "analytics_expected.json"
# Different on every seed or every day, or the same for everyone: left out of the pin.
DROPPED = frozenset(
    {
        "id",
        "today",
        "eta",
        "hexcolor",
        "definition",
        "risk_matrix",
        "risk_assessment",
        "levels_count",
        "description",
    }
)


def project(value: Any) -> Any:
    """The overview without what changes between seeds or days."""
    if isinstance(value, dict):
        return {k: project(v) for k, v in sorted(value.items()) if k not in DROPPED}
    if isinstance(value, list):
        return [project(v) for v in value]
    return value


@pytest.fixture(autouse=True)
def _demo_settings(settings: Any, tmp_path: Any) -> None:
    settings.DEMO_PASSWORD = "Demo-Fixture-Pass-2026!"
    settings.ATTACHMENT_ROOT = str(tmp_path)


def test_each_persona_sees_the_pinned_numbers(root, django_capture_on_commit_callbacks):
    demo.seed()
    got = {email: project(overview(User.objects.get(email=email))) for email, *_ in demo.USERS}
    if os.environ.get("UPDATE_ANALYTICS_FIXTURE"):
        FIXTURE.parent.mkdir(exist_ok=True)
        FIXTURE.write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    expected = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for email in expected:
        assert got[email] == expected[email], email
    # The documented world (docs/09): the analyst sees both domains.
    analyst = expected["analyst@demo.local"]
    assert analyst["controls"]["overdue"]["count"] == 3
    assert analyst["evidences"]["expired"] == 2
    assert analyst["risks"]["count"] == 8
    assert analyst["risks"]["high"]["count"] == 3
