"""Shared fixtures. Tests run on PostgreSQL (Spec §3)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from knox.models import AuthToken
from rest_framework.test import APIClient

from iam import rbac
from iam.builtins import DOMAIN_GROUP_ROLES
from iam.models import Folder, User, UserGroup

PASSWORD = "Correct-Horse-Battery-9"


@pytest.fixture(autouse=True, scope="session")
def _huey_inline() -> Any:
    """R2-1: worker tasks run inline, with in-memory storage (no SQLite file, no consumer)."""
    from huey.contrib.djhuey import HUEY

    HUEY.immediate = True
    yield


@pytest.fixture(autouse=True)
def _clear_cache(request: pytest.FixtureRequest) -> Any:
    """Login throttle counters live in the DB cache (ADR-0003); reset them for DB tests only."""
    uses_db = request.node.get_closest_marker("django_db") or {"db", "transactional_db"} & set(
        request.fixturenames
    )
    if uses_db:
        from django.core.cache import cache

        cache.clear()
    yield


@pytest.fixture
def root(db: Any) -> Folder:
    return Folder.get_root_folder()


@pytest.fixture
def make_domain(root: Folder) -> Callable[..., Folder]:
    def _make(name: str, parent: Folder | None = None) -> Folder:
        return Folder.objects.create(
            name=name, parent_folder=parent or root, content_type=Folder.ContentType.DOMAIN
        )

    return _make


@pytest.fixture
def make_user(db: Any) -> Callable[..., User]:
    counter = {"n": 0}

    def _make(email: str | None = None, *, superuser: bool = False, **extra: Any) -> User:
        counter["n"] += 1
        email = email or f"user{counter['n']}@example.test"
        if superuser:
            return User.objects.create_superuser(email=email, password=PASSWORD, **extra)
        return User.objects.create_user(email=email, password=PASSWORD, **extra)

    return _make


def grant(user: User, domain: Folder, role_name: str) -> None:
    """Put a user in the builtin `<domain> - <role>` group."""
    assert role_name in DOMAIN_GROUP_ROLES
    UserGroup.objects.get(folder=domain, name=f"{domain.name} - {role_name}").users.add(user)
    rbac.clear_cache(user)


@pytest.fixture
def client_for() -> Callable[[User], APIClient]:
    def _client(user: User) -> APIClient:
        client = APIClient()
        _, token = AuthToken.objects.create(user=user)
        client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        return client

    return _client


@pytest.fixture
def admin_user(make_user: Callable[..., User]) -> User:
    return make_user("admin@example.test", superuser=True)


@pytest.fixture
def admin_client(admin_user: User, client_for: Callable[[User], APIClient]) -> APIClient:
    return client_for(admin_user)
