"""Simulated delivery. Moves orders forward by processing saved events.

Events live in PostgreSQL, so progress survives a restart, and SKIP LOCKED lets several copies
of the app share the work without handling the same event at once.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.config import Settings
from app.database import Database
from app.models import Order, OrderEvent, OutboxEvent
from app.services.orders import FINAL, schedule_next_step
from app.services.switches import is_on

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
POLL_SECONDS = 1


async def process_next(database: Database, settings: Settings) -> bool:
    """Handle one due event. Return False when there is nothing to do."""
    due = (
        select(OutboxEvent)
        .where(
            OutboxEvent.processed_at.is_(None),
            OutboxEvent.failed_at.is_(None),
            OutboxEvent.run_at <= datetime.now(UTC),
        )
        .order_by(OutboxEvent.run_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    async with database.sessions() as session, session.begin():
        event = await session.scalar(due)
        if event is None:
            return False
        try:
            # A nested transaction undoes a failed step but keeps the event locked.
            async with session.begin_nested():
                order = await session.get_one(Order, event.order_id, with_for_update=True)
                # Skip repeats, and orders cancelled in the meantime.
                if order.status == event.payload["from"]:
                    order.status = event.payload["to"]
                    session.add(OrderEvent(order_id=order.id, status=order.status))
                    if order.status not in FINAL:
                        schedule_next_step(session, order, settings)
            event.processed_at = datetime.now(UTC)
        except Exception as exc:
            logger.exception("order_step_failed")
            event.attempts += 1
            event.last_error = type(exc).__name__
            if event.attempts >= MAX_ATTEMPTS:
                event.failed_at = datetime.now(UTC)
            else:
                event.run_at = datetime.now(UTC) + timedelta(seconds=2**event.attempts)
    return True


async def run_simulator(database: Database, settings: Settings) -> None:
    """Run until cancelled. A database outage only pauses it."""
    while True:
        try:
            async with database.sessions() as session:
                running = await is_on(session, settings, "simulator")
            if running and await process_next(database, settings):
                continue
        except Exception as exc:
            logger.warning("simulator_paused", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(POLL_SECONDS)
