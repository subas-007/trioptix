"""`python manage.py seed_demo [--reset]` (Spec §13, FR-PLT-10)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core import demo


class Command(BaseCommand):
    help = "Load the synthetic demo data. With --reset, remove the previous demo data first."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--reset", action="store_true", help="Delete demo data, then load it again.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["reset"] and demo.present():
            self.stdout.write("Demo data is already loaded. Use --reset to load it again.")
            return
        try:
            counts = demo.seed(reset_first=options["reset"])
        except demo.DemoError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS("Demo data loaded: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        )
