"""R3-4: the worker reads the status of open tickets every 15 minutes."""

from __future__ import annotations

from huey import crontab
from huey.contrib.djhuey import db_periodic_task

from integrations.models import Connection, Ticket


@db_periodic_task(crontab(minute="*/15"))
def refresh_open_tickets() -> int:
    from integrations.ticket_views import refresh

    count = 0
    open_tickets = Ticket.objects.filter(
        is_done=False, connection__enabled=True, connection__kind__in=Connection.TICKET_KINDS
    ).select_related("connection")
    for ticket in open_tickets.iterator(chunk_size=200):
        refresh(ticket)
        count += 1
    return count
