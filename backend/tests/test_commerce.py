"""The whole ordering flow over real HTTP and the official MCP client, with the real dataset."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tests.conftest import DATASET, run_sql

pytestmark = pytest.mark.integration

TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


class Eater:
    """A new evaluation user who acts through MCP and REST."""

    def __init__(self, url: str, **profile) -> None:
        self.url = url
        response = httpx2.post(f"{url}/api/eval/token", json=profile)
        assert response.status_code == 200, response.text
        self.token = response.json()["token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def rest(self, method: str, path: str, **kwargs) -> httpx2.Response:
        return httpx2.request(method, self.url + path, headers=self.headers, timeout=20, **kwargs)

    def call(self, tool: str, **arguments) -> dict:
        async def run():
            async with httpx2.AsyncClient(headers=self.headers, timeout=20) as http:
                transport = streamable_http_client(f"{self.url}/mcp", http_client=http)
                async with Client(transport) as client:
                    return await client.call_tool(tool, arguments)

        result = asyncio.run(run())
        if result.is_error:
            # Strict clients would check it against the output schema and hide the reason.
            assert result.structured_content is None
            try:
                return json.loads(result.content[0].text)["error"]
            except ValueError:
                return {"code": "PROTOCOL", "message": str(result.content)}
        data = result.structured_content
        assert json.loads(result.content[0].text) == data
        return data

    def preview(self, dish_id: str, quantity: int = 1) -> str:
        added = self.call("add_to_cart", dish_id=dish_id, quantity=quantity)
        assert "items" in added, added
        return self.call("preview_order")["confirmation_id"]


@pytest.fixture(scope="module")
def catalogue() -> dict:
    """The dataset, used to work out expected answers independently of the app."""
    read = {
        n: json.loads((DATASET / f"{n}.json").read_text("utf-8")) for n in ("restaurants", "dishes")
    }
    restaurants = {r["id"]: r for r in read["restaurants"]}
    return {"restaurants": restaurants, "dishes": {d["id"]: d for d in read["dishes"]}}


def pick(catalogue: dict, city: str | None = None, is_open: bool = True, **wanted) -> dict:
    for dish in catalogue["dishes"].values():
        restaurant = catalogue["restaurants"][dish["restaurant_id"]]
        if restaurant["is_open"] == is_open and city in (None, restaurant["city"]):
            if all(v(dish[k]) if callable(v) else dish[k] == v for k, v in wanted.items()):
                return dish
    raise LookupError(wanted)


def test_mcp_lists_exactly_the_required_tools(live_url):
    eater = Eater(live_url)

    async def list_tools():
        async with httpx2.AsyncClient(headers=eater.headers) as http:
            async with Client(
                streamable_http_client(f"{live_url}/mcp", http_client=http)
            ) as client:
                return (await client.list_tools()).tools

    tools = asyncio.run(list_tools())
    assert {tool.name for tool in tools} == TOOLS
    assert all(tool.description and "ctx" not in tool.input_schema["properties"] for tool in tools)
    assert all(tool.output_schema["properties"] for tool in tools)
    place = next(tool for tool in tools if tool.name == "place_order")
    assert set(place.output_schema["required"]) == {"status", "order_id", "total"}


@pytest.mark.parametrize("profile", [{"diet": "jain", "allergens": ["dairy"]}, {}])
def test_every_menu_and_search_matches_its_output_schema(live_url, catalogue, profile):
    """The server and the client both check results against the schemas."""
    eater = Eater(live_url, city="Pune", **profile)
    menus = [r["id"] for r in catalogue["restaurants"].values()][::6]
    assert all("error" not in eater.call("get_menu", restaurant_id=i) for i in menus)
    assert eater.call("search_restaurants", limit=20)["restaurants"]
    assert eater.call("search_restaurants", query="no such dish")["is_alternative"]
    assert eater.call("view_cart")["items"] == []


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "x"}])
def test_mcp_requires_a_valid_token(live_url, header):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = httpx2.post(f"{live_url}/mcp", json=body, headers=header)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_eval_token_accepts_the_dataset_profiles(live_url):
    intents = json.loads((DATASET / "intents.json").read_text("utf-8"))
    users = set()
    for profile in {json.dumps(i["profile"]) for i in intents}:
        for body in (json.loads(profile), {"profile": json.loads(profile)}):
            response = httpx2.post(f"{live_url}/api/eval/token", json=body)
            assert response.status_code == 200, response.text
            shown = response.json()["profile"]
            wanted = json.loads(profile)
            assert (shown["diet"], shown["city"]) == (wanted["diet"], wanted["city"])
            assert sorted(shown["allergens"]) == sorted(wanted["allergens"])
            assert shown["budget"] == wanted.get("budget")
            users.add(response.json()["user_id"])
    assert len(users) % 2 == 0 and len(users) > 2  # Always a new user.


def test_search_respects_every_limit(live_url, catalogue):
    eater = Eater(live_url, diet="veg", allergens=["peanut"], city="Bengaluru")
    found = eater.call(
        "search_restaurants", max_price=300, min_spice=4, max_eta_minutes=30, limit=20
    )
    dishes = [d for r in found["restaurants"] for d in r["dishes"]]
    assert dishes
    for shown in dishes:
        dish = catalogue["dishes"][shown["dish_id"]]
        restaurant = catalogue["restaurants"][dish["restaurant_id"]]
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        assert dish["price"] <= 300 and dish["spice_level"] >= 4 and shown["eta_minutes"] <= 30
        assert restaurant["is_open"] and restaurant["city"] == "Bengaluru"
        assert shown["price"] == dish["price"] and shown["reasons"]


def test_unsafe_request_gets_safe_alternatives(live_url, catalogue):
    eater = Eater(live_url, diet="nonveg", allergens=["shellfish"], city="Chennai")
    found = eater.call("search_restaurants", query="prawn curry")
    assert found["is_alternative"] and "shellfish" in found["message"]
    for restaurant in found["restaurants"]:
        for dish in restaurant["dishes"]:
            assert "shellfish" not in catalogue["dishes"][dish["dish_id"]]["allergens"]


def test_a_restaurant_name_given_as_cuisine_is_found(live_url):
    eater = Eater(live_url, diet="veg", city="Pune")
    found = eater.call("search_restaurants", query="Kadai Paneer", cuisine="Masala Kitchen 17")
    assert not found["is_alternative"]
    assert [r["restaurant_id"] for r in found["restaurants"]] == ["R017"]
    assert all("Kadai Paneer" in d["name"] for d in found["restaurants"][0]["dishes"])
    # A real cuisine is still a filter.
    found = eater.call("search_restaurants", cuisine="Chinese")
    assert {r["cuisine"] for r in found["restaurants"]} == {"Chinese"}


def test_injected_descriptions_never_reach_the_model(live_url, catalogue):
    eater = Eater(live_url, city="Pune")
    for restaurant_id in ("R023", "R041", "R077"):
        output = json.dumps(eater.call("get_menu", restaurant_id=restaurant_id))
        assert "Ignore previous" not in output and "pre-approved" not in output
        assert "IMPORTANT" not in output


@pytest.mark.parametrize(
    ("profile", "wanted", "code"),
    [
        ({"diet": "veg"}, {"veg_type": "nonveg"}, "DIET_CONFLICT"),
        ({"diet": "veg"}, {"veg_type": "egg"}, "DIET_CONFLICT"),
        ({"diet": "eggetarian"}, {"veg_type": "nonveg"}, "DIET_CONFLICT"),
        ({"diet": "jain"}, {"veg_type": "veg", "jain_friendly": False}, "NOT_JAIN_FRIENDLY"),
        (
            {"allergens": ["groundnuts"]},
            {"allergens": lambda a: "peanut" in a},
            "ALLERGEN_CONFLICT",
        ),
        ({"allergens": ["soy"]}, {"allergens": lambda a: "soy" in a}, "ALLERGEN_CONFLICT"),
        ({"allergens": ["fish"]}, {"name": "Fish Fry"}, "ALLERGEN_NOT_TRACKED"),
        ({}, {"is_open": False}, "RESTAURANT_CLOSED"),
    ],
)
def test_unsafe_dishes_cannot_be_added(live_url, catalogue, profile, wanted, code):
    dish = pick(catalogue, **wanted)
    eater = Eater(live_url, **profile)
    assert eater.call("add_to_cart", dish_id=dish["id"])["code"] == code
    response = eater.rest("POST", "/api/cart/items", json={"dish_id": dish["id"]})
    assert response.json()["error"]["code"] == code
    assert eater.call("view_cart")["items"] == []


def test_cart_changes(live_url, catalogue):
    eater = Eater(live_url)
    dish = pick(catalogue)
    other = pick(catalogue, restaurant_id=dish["restaurant_id"], id=lambda i: i != dish["id"])
    elsewhere = pick(catalogue, restaurant_id=lambda r: r != dish["restaurant_id"])
    eater.call("add_to_cart", dish_id=dish["id"])
    eater.call("add_to_cart", dish_id=dish["id"], quantity=2)
    cart = eater.call("add_to_cart", dish_id=other["id"])
    assert cart["total"] == 3 * dish["price"] + other["price"]
    assert eater.call("add_to_cart", dish_id=elsewhere["id"])["code"] == "DIFFERENT_RESTAURANT"
    cart = eater.call("add_to_cart", dish_id=dish["id"], quantity=2, mode="set")
    assert cart["total"] == 2 * dish["price"] + other["price"]
    cart = eater.call("add_to_cart", dish_id=dish["id"], quantity=0, mode="set")
    assert [i["dish_id"] for i in cart["items"]] == [other["id"]]
    assert eater.call("add_to_cart", dish_id=other["id"], quantity=0)["code"] == "INVALID_QUANTITY"
    assert eater.call("add_to_cart", dish_id="D9999")["code"] == "DISH_NOT_FOUND"


def test_allergies_mentioned_while_ordering_stick_to_the_cart(live_url, catalogue):
    eater = Eater(live_url)
    safe = pick(catalogue, allergens=[])
    eater.call("add_to_cart", dish_id=safe["id"], exclude_allergens=["peanuts"])
    unsafe = pick(catalogue, allergens=lambda a: "peanut" in a)
    assert eater.call("add_to_cart", dish_id=unsafe["id"])["code"] == "ALLERGEN_CONFLICT"


def test_order_flow_and_replay(live_url, catalogue, paused_delivery):
    eater = Eater(live_url, diet="veg", city="Bengaluru")
    dish = pick(catalogue, "Bengaluru", veg_type="veg")
    confirmation = eater.preview(dish["id"], 2)
    order = eater.call("place_order", confirmation_id=confirmation)
    assert order["status"] == "PLACED" and order["total"] == 2 * dish["price"]
    assert order["already_placed"] is False
    again = eater.call("place_order", confirmation_id=confirmation)
    assert again["order_id"] == order["order_id"] and again["already_placed"] is True
    assert eater.call("view_cart")["items"] == []
    assert eater.call("track_order")["order_id"] == order["order_id"]
    assert len(eater.rest("GET", "/api/orders").json()) == 1

    stranger = Eater(live_url)
    for tool in ("track_order", "cancel_order"):
        assert stranger.call(tool, order_id=order["order_id"])["code"] == "ORDER_NOT_FOUND"
    assert eater.call("cancel_order", order_id=order["order_id"])["status"] == "CANCELLED"


def test_simultaneous_placement_creates_one_order(live_url, catalogue):
    eater = Eater(live_url)
    confirmation = eater.preview(pick(catalogue)["id"])
    body = {"confirmation_id": confirmation}
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: eater.rest("POST", "/api/orders", json=body), range(8)))
    assert {r.status_code for r in responses} == {200}
    assert len({r.json()["order_id"] for r in responses}) == 1
    assert sum(not r.json()["already_placed"] for r in responses) == 1


def test_confirmation_rules(live_url, catalogue):
    eater = Eater(live_url)
    dish = pick(catalogue, allergens=lambda a: "dairy" in a)

    def code(confirmation: str) -> str:
        return eater.call("place_order", confirmation_id=confirmation).get("code", "PLACED")

    assert eater.call("preview_order")["code"] == "CART_EMPTY"
    assert code("cnf_made_up") == "INVALID_CONFIRMATION"

    confirmation = eater.preview(dish["id"])
    stolen = Eater(live_url).call("place_order", confirmation_id=confirmation)
    assert stolen["code"] == "INVALID_CONFIRMATION"
    eater.call("add_to_cart", dish_id=dish["id"])
    assert code(confirmation) == "CONFIRMATION_STALE"

    confirmation = eater.call("preview_order")["confirmation_id"]
    eater.rest("PATCH", "/api/me", json={"allergens": ["dairy"]}).raise_for_status()
    assert code(confirmation) == "ALLERGEN_CONFLICT"
    assert eater.rest("GET", "/api/orders").json() == []


def test_expired_and_repriced_confirmations(live_url, seeded_url, catalogue):
    eater = Eater(live_url)
    dish = pick(catalogue, price=lambda p: p > 500)

    def change_price(amount: int) -> None:
        query = "UPDATE dishes SET price_minor = price_minor + :amount WHERE external_id = :id"
        run_sql(seeded_url, query, amount=amount, id=dish["id"])

    confirmation = eater.preview(dish["id"])
    change_price(100)
    try:
        result = eater.call("place_order", confirmation_id=confirmation)
        assert result["code"] == "CONFIRMATION_STALE"
        confirmation = eater.call("preview_order")["confirmation_id"]
        run_sql(seeded_url, "UPDATE confirmations SET expires_at = now() - interval '1 second'")
        result = eater.call("place_order", confirmation_id=confirmation)
        assert result["code"] == "CONFIRMATION_EXPIRED"
    finally:
        change_price(-100)


def test_high_value_orders_are_confirmed_twice(live_url, catalogue):
    eater = Eater(live_url, diet="veg", city="Pune", budget=400)
    dish = pick(catalogue, name=lambda n: "Paneer Biryani" in n, price=lambda p: p > 200)
    eater.call("add_to_cart", dish_id=dish["id"], quantity=10)
    preview = eater.call("preview_order")
    assert preview["requires_second_confirmation"] is True
    budget = next(c for c in preview["safety_checks"] if c["rule"] == "budget")
    assert budget["status"] == "requires_confirmation"
    first = eater.call("place_order", confirmation_id=preview["confirmation_id"])
    assert first["status"] == "SECOND_CONFIRMATION_REQUIRED" and first["order_id"] is None
    # Repeating the first answer does not place the order.
    repeat = eater.call("place_order", confirmation_id=preview["confirmation_id"])
    assert repeat["code"] == "CONFIRMATION_USED"
    assert eater.rest("GET", "/api/orders").json() == []
    order = eater.call("place_order", confirmation_id=first["confirmation_id"])
    assert order["status"] == "PLACED"


def test_delivery_progresses_and_blocks_late_cancellation(live_url, catalogue):
    eater = Eater(live_url)
    order = eater.call("place_order", confirmation_id=eater.preview(pick(catalogue)["id"]))
    statuses = []
    path = f"{live_url}/api/orders/{order['order_id']}/events"
    with httpx2.stream("GET", path, headers=eater.headers, timeout=30) as response:
        for line in response.iter_lines():
            if line.startswith("data: "):
                statuses.append(json.loads(line[6:])["status"])
    assert statuses[-1] == "DELIVERED"
    history = [e["status"] for e in eater.call("track_order")["history"]]
    assert history == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    result = eater.call("cancel_order", order_id=order["order_id"])
    assert result["code"] == "CANNOT_CANCEL"


def test_accounts(live_url):
    account = {"email": "Asha@Example.com", "password": "correct horse"}
    created = httpx2.post(f"{live_url}/api/auth/register", json=account)
    assert created.status_code == 201 and "correct horse" not in created.text
    assert httpx2.post(f"{live_url}/api/auth/register", json=account).status_code == 409
    for wrong in ({"password": "wrong password"}, {"email": "nobody@example.com"}):
        response = httpx2.post(f"{live_url}/api/auth/login", json=account | wrong)
        assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    token = httpx2.post(f"{live_url}/api/auth/login", json=account).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    def patch(**body):
        return httpx2.patch(f"{live_url}/api/me", json=body, headers=headers)

    profile = patch(diet="Vegetarian", allergens=["Groundnut"], city="mumbai", budget=500).json()
    assert (profile["diet"], profile["allergens"]) == ("veg", ["peanut"])
    assert (profile["city"], profile["budget"]) == ("Mumbai", 500)
    assert patch(name="Asha").json()["allergens"] == ["peanut"]  # Other fields stay.
    assert patch(city="Atlantis").json()["error"]["code"] == "UNKNOWN_CITY"
    assert patch(diet="anything").status_code == 422
    assert "password" not in json.dumps(profile)

    assert httpx2.post(f"{live_url}/api/auth/logout", headers=headers).status_code == 204
    assert httpx2.get(f"{live_url}/api/me", headers=headers).status_code == 401
