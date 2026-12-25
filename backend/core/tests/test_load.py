"""P2-4: the load-test data set, at a small scale."""

from __future__ import annotations

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from core import load
from core.models import RequirementAssessment, RiskScenario
from iam import rbac
from iam.models import User

pytestmark = pytest.mark.django_db


@override_settings(DEMO_DATA_ENABLED=True, DEMO_PASSWORD="Demo-Pass-2026-x")
def test_seed_reset_and_seed_again() -> None:
    counts = load.seed(0.01)
    assert counts["users"] == 2
    assert counts["applied_controls"] == 100
    assert counts["audits"] == 1
    assert counts["requirement_assessments"] > 900  # NIST SP 800-53: about 1,000 requirements
    assert counts["risk_scenarios"] == 10
    answered = RequirementAssessment.objects.filter(folder__name__startswith=load.PREFIX, status="done")
    assert answered.exists()
    rated = RiskScenario.objects.filter(risk_assessment__folder__name__startswith=load.PREFIX)
    assert all(s.current_level >= 0 for s in rated)
    assert all(s.assets.count() == 2 and s.applied_controls.count() == 3 for s in rated)
    user = User.objects.get(email="user0@load.test")
    assert rbac.allowed_folder_ids(user, "view_appliedcontrol")  # an analyst in one load domain

    with pytest.raises(load.LoadError):
        load.seed(0.01)
    load.reset()
    assert not load.present()
    assert not User.objects.filter(email__endswith="@load.test").exists()
    assert load.seed(0.01)["applied_controls"] == 100


@override_settings(DEMO_DATA_ENABLED=False)
def test_the_command_needs_a_test_stack() -> None:
    with pytest.raises(CommandError, match="DEMO_DATA_ENABLED"):
        call_command("seed_load", "--scale", "0.01")
