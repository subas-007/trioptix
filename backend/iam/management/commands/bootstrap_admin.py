"""LG-02 ENV_BOOTSTRAP: create the first administrator from ADMIN_EMAIL/ADMIN_PASSWORD, once."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from iam.models import User


class Command(BaseCommand):
    help = "Create the first administrator from ADMIN_EMAIL / ADMIN_PASSWORD when no user exists."

    def handle(self, *args: Any, **options: Any) -> None:
        email, password = settings.ADMIN_EMAIL.strip(), settings.ADMIN_PASSWORD
        if not email or not password:
            self.stdout.write("bootstrap_admin: ADMIN_EMAIL/ADMIN_PASSWORD not set, skipping")
            return
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute('LOCK TABLE "iam_user" IN EXCLUSIVE MODE')
            if User.objects.exists():
                self.stdout.write("bootstrap_admin: users already exist, skipping")
                return
            try:
                password_validation.validate_password(password, User(email=email))
            except Exception as exc:
                raise CommandError(
                    f"ADMIN_PASSWORD rejected: {'; '.join(getattr(exc, 'messages', []))}"
                ) from exc
            User.objects.create_superuser(email=email, password=password, first_login=False)
        self.stdout.write(f"bootstrap_admin: created administrator {email}")
