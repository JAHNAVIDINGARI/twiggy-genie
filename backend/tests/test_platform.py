"""Off switches, admin, metrics, group orders, the meal planner and weather."""

import asyncio

import httpx2
import pytest

from app.services import weather
from tests.conftest import ADMIN_KEY
from tests.test_agent import Chatter, model  # noqa: F401
from tests.test_commerce import Eater, catalogue, pick  # noqa: F401

pytestmark = pytest.mark.integration
ADMIN = {"Authorization": f"Bearer {ADMIN_KEY}"}


@pytest.fixture
def switch(live_url):
    used = set()

    def change(name, enabled=False):
        used.add(name)
        url = f"{live_url}/api/admin/switches/{name}"
        response = httpx2.put(url, json={"enabled": enabled}, headers=ADMIN)
        assert response.status_code == 200, response.text
        return response.json()

    yield change
    for name in used:
        change(name, True)


def test_admin_needs_the_key(live_url, client):
    for headers in ({}, {"Authorization": "Bearer wrong"}, Eater(live_url).headers):
        for path in ("/api/admin/status", "/metrics"):
            assert httpx2.get(live_url + path, headers=headers).status_code == 401
    assert httpx2.put(f"{live_url}/api/admin/switches/agent", json={"enabled": False}).is_error


def test_switches_work_without_a_restart(live_url, switch, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Delhi", veg_type="veg", price=lambda p: p < 1000)
    eater = Chatter(live_url, diet="veg", city="Delhi")
    confirmation = eater.preview(dish["id"])

    switch("order_placement")
    assert eater.call("place_order", confirmation_id=confirmation)["code"] == "ORDERING_DISABLED"
    switch("order_placement", True)
    assert eater.call("place_order", confirmation_id=confirmation)["status"] == "PLACED"

    switch("mcp_writes")
    assert eater.call("add_to_cart", dish_id=dish["id"])["code"] == "MCP_WRITES_DISABLED"
    assert eater.call("view_cart")["items"] == []  # Reading still works.

    switch("eval_token")
    assert httpx2.post(f"{live_url}/api/eval/token").status_code == 503

    switch("llm")
    assert eater.say("dosa")["usage"]["mode"] == "basic"
    assert model.seen == []

    states = {s["name"]: s["enabled"] for s in switch("agent")["switches"]}
    assert not states["agent"] and states["simulator"]
    assert eater.say("dosa", status=503)["code"] == "AGENT_DISABLED"

    unknown = httpx2.put(
        f"{live_url}/api/admin/switches/nope", json={"enabled": False}, headers=ADMIN
    )
    assert unknown.status_code == 404


def test_status_and_metrics(live_url, model):  # noqa: F811
    user = Chatter(live_url, city="Pune")
    model.answers = [[("search_restaurants", {"query": "dosa"})], "Here."]
    user.say("dosa")
    status = httpx2.get(f"{live_url}/api/admin/status", headers=ADMIN).json()
    chat = {row["mode"]: row for row in status["last_24_hours"]["chat"]}
    assert chat["ai"]["messages"] >= 1 and chat["ai"]["tokens"] >= 220
    text = httpx2.get(f"{live_url}/metrics", headers=ADMIN).text
    assert 'twiggy_tool_call_seconds_count{status="ok",tool="search_restaurants"}' in text
    assert 'route="/api/chat"' in text and user.conversation not in text


# ---- Group orders ----


def test_a_group_cart_suits_everyone(live_url, catalogue, paused_delivery):  # noqa: F811
    host = Eater(live_url, diet="nonveg", city="Delhi")
    guest = Eater(live_url, diet="veg", allergens=["peanut"], city="Mumbai")
    stranger = Eater(live_url)
    chicken = pick(catalogue, city="Delhi", veg_type="nonveg", allergens=[])
    peanut = pick(catalogue, city="Delhi", veg_type="veg", allergens=lambda a: "peanut" in a)
    safe = pick(catalogue, city="Delhi", veg_type="veg", allergens=[])

    code = host.rest("POST", "/api/groups").json()["code"]
    assert host.rest("POST", "/api/groups").json()["code"] == code
    confirmation = host.preview(safe["id"])

    path = f"/api/groups/{code}"
    assert guest.rest("GET", path).status_code == 404
    joined = guest.rest("POST", f"/api/groups/{code.lower()}/join").json()
    assert joined["diet"] == "veg" and joined["allergens"] == ["peanut"]
    assert joined["is_host"] is False and "delivery_address" not in joined["cart"]
    # Joining changed what is safe, so the earlier preview no longer counts.
    assert host.call("place_order", confirmation_id=confirmation)["code"] == "CONFIRMATION_STALE"

    assert host.call("add_to_cart", dish_id=chicken["id"])["code"] == "DIET_CONFLICT"
    assert host.call("add_to_cart", dish_id=peanut["id"])["code"] == "ALLERGEN_CONFLICT"
    item = {"dish_id": safe["id"], "quantity": 2}
    assert stranger.rest("POST", f"{path}/items", json=item).status_code == 404
    group = guest.rest("POST", f"{path}/items", json=item).json()
    assert group["cart"]["items"][0]["quantity"] == 3
    assert guest.call("view_cart")["items"] == []  # The guest's own cart is separate.

    found = guest.rest("GET", f"{path}/dishes", params={"query": "dosa"}).json()
    assert found["city"] == "Delhi" and found["applied"]["allergens"] == ["peanut"]
    assert "reasons" not in str(found)

    confirmation = host.call("preview_order")["confirmation_id"]
    assert guest.call("place_order", confirmation_id=confirmation)["code"] == "INVALID_CONFIRMATION"
    guest.rest("PATCH", "/api/me", json={"diet": "jain", "allergens": safe["allergens"]})
    if not safe["jain_friendly"]:
        assert "code" in host.call("place_order", confirmation_id=confirmation)

    assert guest.rest("POST", f"{path}/leave").status_code == 204
    assert host.rest("GET", path).json()["diet"] == "nonveg"
    assert host.rest("POST", f"{path}/leave").status_code == 204
    assert host.rest("GET", "/api/groups").json() == []


# ---- Planner, memory and weather ----


def test_meal_plan_is_safe_varied_and_within_budget(live_url, catalogue):  # noqa: F811
    eater = Eater(live_url, diet="veg", allergens=["dairy"], city="Bengaluru")
    plan = eater.rest("POST", "/api/meal-plan", json={"days": 5, "budget": 1500}).json()
    dishes = [catalogue["dishes"][m["dish_id"]] for m in plan["meals"]]
    assert len(dishes) == 5 and len({d["id"] for d in dishes}) == 5
    assert sum(d["price"] for d in dishes) == plan["total"] <= 1500
    assert all(d["veg_type"] == "veg" and "dairy" not in d["allergens"] for d in dishes)
    assert len({m["cuisine"] for m in plan["meals"]}) >= 3
    low = eater.rest("POST", "/api/meal-plan", json={"days": 5, "budget": 5}).json()
    assert low["meals"] == [] and low["message"]


def test_genie_knows_what_you_often_order(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Delhi", veg_type="veg", price=lambda p: p < 1000)
    user = Chatter(live_url, diet="veg", city="Delhi")
    user.call("place_order", confirmation_id=user.preview(dish["id"]))
    model.answers = ["Hello!"]
    user.say("hi")
    sent = model.seen[-1]["messages"][-1].user
    assert f'"often_ordered": ["{dish["name"]}"]' in sent


def test_weather_failures_are_harmless(monkeypatch):
    answers = [
        httpx2.Response(200, json={"current": {"temperature_2m": 33.4, "precipitation": 0.2}}),
        httpx2.Response(500),
        httpx2.Response(200, json={"unexpected": True}),
    ]
    real = httpx2.AsyncClient
    transport = httpx2.MockTransport(lambda _: answers.pop(0))
    monkeypatch.setattr(httpx2, "AsyncClient", lambda **_: real(transport=transport))
    monkeypatch.setattr(weather, "_cache", {})
    ask = weather.current_weather
    assert asyncio.run(ask(1, 1)) == "33°C, hot, raining"
    assert asyncio.run(ask(1, 1)) == "33°C, hot, raining"  # Remembered: no second request.
    assert asyncio.run(ask(2, 2)) is None
    assert asyncio.run(ask(3, 3)) is None
