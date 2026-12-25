"""P2-2: the production check warns on each laptop setting, and on nothing once they are right."""

from __future__ import annotations

import string

import pytest
from django.test import override_settings

from core.deploy_checks import production_settings

GOOD = {
    "DEMO_DATA_ENABLED": False,
    "E2E_CLOCK_ENABLED": False,
    "SECRET_KEY": string.ascii_letters + string.digits,  # long and varied, and plainly not a secret
    "INTEGRATIONS_KEY": "a-fernet-key",
    "MAIL_ENABLED": True,
    "APP_URL": "https://grc.example.com",
    "ALLOWED_HOSTS": ["grc.example.com", "backend"],
}


def _ids(**changes: object) -> list[str]:
    with override_settings(**{**GOOD, **changes}):
        return [m.id for m in production_settings()]


def test_a_production_setup_passes():
    assert _ids() == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"DEMO_DATA_ENABLED": True}, "trioptix.W001"),
        ({"E2E_CLOCK_ENABLED": True}, "trioptix.W002"),
        ({"SECRET_KEY": "short-key"}, "trioptix.W003"),
        ({"SECRET_KEY": "a" * 60}, "trioptix.W003"),
        ({"INTEGRATIONS_KEY": ""}, "trioptix.W004"),
        ({"MAIL_ENABLED": False}, "trioptix.W005"),
        ({"APP_URL": "http://grc.example.com"}, "trioptix.W006"),
        ({"ALLOWED_HOSTS": ["*"]}, "trioptix.W007"),
    ],
)
def test_each_laptop_setting_warns(changes, expected):
    assert _ids(**changes) == [expected]


def test_the_check_runs_with_deploy_only():
    from django.core.checks import run_checks

    with override_settings(**{**GOOD, "DEMO_DATA_ENABLED": True}):
        assert "trioptix.W001" in {m.id for m in run_checks(include_deployment_checks=True)}
        assert "trioptix.W001" not in {m.id for m in run_checks()}
