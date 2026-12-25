"""`python manage.py seed_load [--scale N] [--reset]` (P2-4): the load-test data set (core.load)."""

from __future__ import annotations

import time
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from core import load


class Command(BaseCommand):
    help = "Load the synthetic load-test data set (Load – domains). Needs DEMO_DATA_ENABLED."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--scale", type=float, default=1.0, help="1 = 10,000 controls, 50 audits ...")
        parser.add_argument("--reset", action="store_true", help="Remove the load data first.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEMO_DATA_ENABLED:
            raise CommandError("Set DEMO_DATA_ENABLED=True: load data is for a test stack only.")
        if not 0 < options["scale"] <= 10:
            raise CommandError("Choose a scale above 0 and at most 10.")
        if options["reset"]:
            load.reset()
        started = time.monotonic()
        try:
            counts = load.seed(options["scale"])
        except load.LoadError as exc:
            raise CommandError(str(exc)) from exc
        took = time.monotonic() - started
        self.stdout.write(
            self.style.SUCCESS(
                f"Load data in {took:.0f} s: " + ", ".join(f"{k} {v}" for k, v in counts.items())
            )
        )
