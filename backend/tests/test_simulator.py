"""The delivery simulator: restarts, several workers and failures."""

import asyncio

import pytest
from sqlalchemy import func, select, update

from app.database import Database
from app.models import Order, OrderEvent, OutboxEvent
from app.services import simulator
from app.services.simulator import MAX_ATTEMPTS, process_next
from tests.conftest import make_settings
from tests.test_commerce import Eater, catalogue, pick  # noqa: F401

pytestmark = pytest.mark.integration


@pytest.fixture
def new_order(live_url, paused_delivery, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Delhi", veg_type="veg", price=lambda p: p < 1000)
    eater = Eater(live_url, diet="veg", city="Delhi")
    return eater.call("place_order", confirmation_id=eater.preview(dish["id"]))["order_id"]


def run(url, action):
    async def execute():
        database = Database(make_settings(url))
        try:
            return await action(database)
        finally:
            await database.close()

    return asyncio.run(execute())


async def make_due(database, order_id):
    async with database.sessions() as session, session.begin():
        query = update(OutboxEvent).where(OutboxEvent.order_id == order_id)
        await session.execute(query.values(run_at=func.now()))


async def pending_event(session, order_id):
    query = select(OutboxEvent).where(
        OutboxEvent.order_id == order_id, OutboxEvent.processed_at.is_(None)
    )
    return await session.scalar(query)


def test_a_new_process_continues_and_workers_do_not_repeat_steps(seeded_url, new_order):
    settings = make_settings(seeded_url, simulator_step_seconds=9999)
    order_only = OutboxEvent.order_id == new_order

    async def scenario(database):
        await make_due(database, new_order)
        await asyncio.gather(*(process_next(database, settings) for _ in range(5)))
        async with database.sessions() as session:
            order = await session.get_one(Order, new_order)
            query = select(OrderEvent.status).where(OrderEvent.order_id == new_order)
            history = (await session.scalars(query.order_by(OrderEvent.id))).all()
            events = await session.scalar(
                select(func.count()).select_from(OutboxEvent).where(order_only)
            )
        return order.status, history, events

    status, history, events = run(seeded_url, scenario)
    # The live app may win the race for the event, but the step must happen exactly once.
    assert (status, history) == ("ACCEPTED", ["PLACED", "ACCEPTED"])
    assert events == 2


def test_failing_steps_are_retried_and_then_stopped(seeded_url, new_order):
    settings = make_settings(seeded_url, simulator_step_seconds=9999)

    async def scenario(database):
        async def take_step():
            """Process this order's event only, inside one short time window."""
            async with database.sessions() as session, session.begin():
                event = await pending_event(session, new_order)
                event.payload = {"from": "PLACED", "to": "NOT_A_STATUS"}
                event.run_at = func.now() - func.make_interval(0, 0, 0, 1)

        attempts = []
        for _ in range(MAX_ATTEMPTS):
            await take_step()
            await process_next(database, settings)
            await asyncio.sleep(0.05)
            async with database.sessions() as session:
                attempts.append((await pending_event(session, new_order)).attempts)
        async with database.sessions() as session:
            event = await pending_event(session, new_order)
            order = await session.get_one(Order, new_order)
            return attempts, event.failed_at, order.status

    attempts, failed_at, status = run(seeded_url, scenario)
    assert attempts[-1] >= MAX_ATTEMPTS
    assert failed_at is not None
    assert status == "PLACED"  # The failed step left nothing behind.


def test_the_loop_survives_a_database_outage(monkeypatch):
    settings = make_settings("postgresql+asyncpg://nobody@database.invalid/none")
    calls = []

    async def always_on(*_):
        return True

    async def fail_once(*_):
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError
        raise asyncio.CancelledError

    monkeypatch.setattr(simulator, "is_on", always_on)
    monkeypatch.setattr(simulator, "process_next", fail_once)
    monkeypatch.setattr(simulator, "POLL_SECONDS", 0)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(simulator.run_simulator(Database(settings), settings))
    assert len(calls) == 2
