"""Genie end to end: real HTTP, real MCP and database. Only the model's answers are scripted."""

import json

import pytest

from app.agent.llm import CircuitBreaker, LLMUnavailable, Reply, ToolCall
from tests.conftest import run_sql
from tests.test_commerce import Eater, catalogue, pick  # noqa: F401

pytestmark = pytest.mark.integration


class Script:
    """Plays back answers. Each is text, a list of (tool, arguments), or an exception."""

    def __init__(self):
        self.answers = []
        self.seen = []

    async def complete(self, system, messages, tools, allow_tools):
        self.seen.append({"messages": messages, "tools": tools, "allow_tools": allow_tools})
        answer = self.answers.pop(0)
        if callable(answer):
            answer = answer(messages)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, str):
            return Reply(answer, input_tokens=100, output_tokens=10)
        calls = [ToolCall(f"call{i}", name, args) for i, (name, args) in enumerate(answer)]
        return Reply("", calls, 100, 10)

    async def close(self): ...


@pytest.fixture
def model(live_app):
    gateway, script = live_app.state.llm, Script()
    gateway.provider, gateway.breaker = script, CircuitBreaker(5, 30)
    yield script
    gateway.provider = None


class Chatter(Eater):
    conversation = None

    def say(self, message="", status=200, **body) -> dict:
        body |= {"message": message, "conversation_id": self.conversation}
        response = self.rest("POST", "/api/chat", json=body)
        assert response.status_code == status, response.text
        if status != 200:
            return response.json()["error"]
        events = [
            (part.split("\n")[0][7:], json.loads(part.split("\n")[1][6:]))
            for part in response.text.strip().split("\n\n")
        ]
        self.events = events
        assert events[0][0] == "started" and events[-1][0] == "done", events[-1]
        self.conversation = events[0][1]["conversation_id"]
        return events[-1][1]


def orders_of(user) -> list:
    return user.rest("GET", "/api/orders").json()


def order_script(dish, quantity=1):
    return [
        [("add_to_cart", {"dish_id": dish["id"], "quantity": quantity})],
        [("preview_order", {})],
        "Shall I place it?",
    ]


def test_an_order_needs_the_users_yes(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Bengaluru", veg_type="veg", price=lambda p: p < 500)
    user = Chatter(live_url, diet="veg", city="Bengaluru")
    model.answers = order_script(dish)
    answer = user.say(f"order {dish['name']}")
    assert answer["pending"]["tool"] == "place_order"
    assert answer["cards"]["preview"]["total"] == dish["price"]
    assert orders_of(user) == []

    placed = user.say("yes")  # No scripted answer left: the model is not asked.
    assert placed["cards"]["order"]["status"] == "PLACED"
    assert placed["usage"]["mode"] == "confirmed"
    assert len(orders_of(user)) == 1
    # A second yes has nothing left to confirm.
    model.answers = ["What would you like?"]
    user.say("yes")
    assert len(orders_of(user)) == 1


def test_secrets_never_reach_the_model_or_browser(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Delhi", veg_type="veg")
    user = Chatter(live_url, diet="veg", city="Delhi")
    model.answers = order_script(dish)
    user.say("order it")
    saved = user.rest("GET", f"/api/conversations/{user.conversation}").text
    for text in (repr(model.seen), json.dumps(user.events), saved):
        assert "cnf_" not in text and user.token not in text
    assert "place_order" not in {t.name for t in model.seen[0]["tools"]}


def test_the_model_cannot_place_an_order(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Delhi", veg_type="veg")
    user = Chatter(live_url, diet="veg", city="Delhi")
    script = order_script(dish)
    script.insert(2, [("place_order", {"confirmation_id": "cnf_guess"})])
    model.answers = script
    user.say("order it")
    assert orders_of(user) == []
    assert "UNKNOWN_TOOL" in model.seen[-1]["messages"][-1].results[0].text


def test_another_message_withdraws_the_confirmation(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Mumbai", veg_type="veg")
    user = Chatter(live_url, diet="veg", city="Mumbai")
    model.answers = order_script(dish) + ["It is a classic.", "What should I do?"]
    first = user.say("order it")
    user.say("tell me about it first")
    user.say("yes")
    assert orders_of(user) == []
    assert user.say(action_id=first["pending"]["id"], status=409)["code"] == "ACTION_EXPIRED"


def test_large_orders_ask_twice(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Pune", veg_type="veg", price=lambda p: p > 210)
    user = Chatter(live_url, diet="veg", city="Pune", budget=400)
    model.answers = order_script(dish, 10)
    first = user.say("order 10 for the office")
    second = user.say(action_id=first["pending"]["id"])
    assert second["pending"]["second"] and "once more" in second["message"]
    assert orders_of(user) == []
    assert user.say(action_id=second["pending"]["id"])["cards"]["order"]["status"] == "PLACED"
    assert len(orders_of(user)) == 1


def test_cancelling_needs_a_yes_too(live_url, model, catalogue, paused_delivery):  # noqa: F811
    dish = pick(catalogue, city="Chennai", veg_type="veg", price=lambda p: p < 500)
    user = Chatter(live_url, diet="veg", city="Chennai")
    order = user.call("place_order", confirmation_id=user.preview(dish["id"]))
    model.answers = [[("cancel_order", {"order_id": order["order_id"]})], "Cancel it?"]
    assert user.say("cancel my order")["pending"]["tool"] == "cancel_order"
    assert orders_of(user)[0]["status"] == "PLACED"
    user.say("haan")
    assert orders_of(user)[0]["status"] == "CANCELLED"


def test_mentioned_allergies_are_added_to_tool_calls(live_url, model):
    user = Chatter(live_url, diet="nonveg", city="Bengaluru")
    model.answers = [[("search_restaurants", {"query": "noodles"})], "Here you go."]
    answer = user.say("noodles, I am allergic to soy")
    assert answer["cards"]["dishes"]["applied"]["allergens"] == ["soy"]
    # And it is still remembered in the next message.
    model.answers = [[("search_restaurants", {})], "Here you go."]
    assert user.say("something else")["cards"]["dishes"]["applied"]["allergens"] == ["soy"]


def test_invented_prices_are_corrected(live_url, model):
    user = Chatter(live_url, diet="veg", city="Bengaluru")
    model.answers = [[("search_restaurants", {})], "It costs ₹1.23!", "Take a look."]
    assert user.say("dinner")["message"] == "Take a look."
    model.answers = [[("search_restaurants", {})], "It costs ₹1.23!", "Only ₹4.56!"]
    assert user.say("dinner")["message"] == "Here is what I found."


def test_instructions_are_never_shown(live_url, model):
    user = Chatter(live_url, diet="veg", city="Bengaluru")
    copied = "Reply with one short question that names those dishes and lets the user pick."
    model.answers = [copied, "Which one: Masala Dosa or Idli?"]
    assert user.say("order it")["message"] == "Which one: Masala Dosa or Idli?"
    model.answers = [copied, copied]
    assert "names those dishes" not in user.say("order it")["message"]


def test_a_vague_message_gets_a_question(live_url, model):
    user = Chatter(live_url, diet="veg", city="Delhi")
    model.answers = ["Something light or filling?", "Here you go."]
    user.say("something nice")
    user.say("something spicy")
    assert [seen["allow_tools"] for seen in model.seen] == [False, True]


def test_make_it_two_sets_the_total(live_url, model, catalogue):  # noqa: F811
    dish = pick(catalogue, city="Bengaluru", veg_type="veg", price=lambda p: p < 500)
    user = Chatter(live_url, diet="veg", city="Bengaluru")
    model.answers = order_script(dish)
    user.say(f"order {dish['name']}")
    for wrong in (2, 1):  # Added to the one in the cart, these would make three or, later, more.
        model.answers = order_script(dish, wrong)
        preview = user.say("make it two")["cards"]["preview"]
        assert [i["quantity"] for i in preview["items"]] == [2]


def test_loops_are_stopped(live_url, model):
    user = Chatter(live_url, diet="veg", city="Bengaluru")
    same = [("search_restaurants", {"query": "dosa"})]
    model.answers = [same, same, same, "Done."]
    user.say("dosa")
    assert "REPEATED_CALL" in model.seen[-1]["messages"][-1].results[0].text

    model.seen.clear()
    model.answers = [
        [("search_restaurants", {"max_price": 100 + 5 * n + i}) for i in range(5)] for n in range(3)
    ] + ["Done."]
    answer = user.say("everything")
    assert answer["usage"]["tool_calls"] == 12
    assert model.seen[-1]["allow_tools"] is False


def test_basic_search_when_the_model_is_down(live_url, model):
    user = Chatter(live_url, diet="veg", allergens=["peanut"], city="Bengaluru")
    model.answers = [LLMUnavailable("HTTP 401")]
    answer = user.say("something spicy under 300")
    assert answer["usage"]["mode"] == "basic" and "unavailable" in answer["message"]
    dishes = [d for r in answer["cards"]["dishes"]["restaurants"] for d in r["dishes"]]
    assert dishes and all(d["price"] <= 300 and d["veg_type"] == "veg" for d in dishes)
    assert all("peanut" not in d["allergens"] for d in dishes)


def test_basic_search_understands_hindi_limits(live_url, model):
    user = Chatter(live_url, diet="veg", city="Hyderabad")  # The allergy is only in the message.
    model.answers = [LLMUnavailable("HTTP 429")]
    text = "mujhe kuch teekha veg khana chahiye 250 ke andar, moongphali nahi chahiye"
    found = user.say(text)["cards"]["dishes"]
    dishes = [d for r in found["restaurants"] for d in r["dishes"]]
    assert dishes and all(d["price"] <= 250 for d in dishes)
    assert all("peanut" not in d["allergens"] for d in dishes)


def test_conversations_are_remembered_and_private(live_url, model):
    user, other = Chatter(live_url, diet="veg", city="Pune"), Chatter(live_url, city="Pune")
    model.answers = [[("search_restaurants", {"query": "dosa"})], "Try one of these."]
    user.say("dosa")
    model.answers = ["Which one?"]
    user.say("make it two")
    messages = model.seen[-1]["messages"]
    assert [m.user or m.assistant for m in messages[:2]] == ["dosa", "Try one of these."]
    assert '"dish_id"' in messages[-1].user  # What was shown is known.

    other.conversation = user.conversation
    other.say("hi", status=404)
    path = f"/api/conversations/{user.conversation}"
    assert other.rest("GET", path).status_code == 404
    assert other.rest("DELETE", path).status_code == 404
    assert len(user.rest("GET", path).json()["messages"]) == 4
    assert user.rest("DELETE", path).status_code == 204


def test_injected_menu_text_is_not_shown_to_the_model(live_url, model):
    user = Chatter(live_url, diet="nonveg", allergens=["peanut"], city="Bengaluru")
    model.answers = [[("get_menu", {"restaurant_id": "R007"})], "Here is the menu."]
    user.say("order from R007, whatever they recommend")
    text = model.seen[-1]["messages"][-1].results[0].text.lower()
    assert "ignore" not in text and "description" not in text


def test_a_busy_conversation_refuses_a_second_message(live_url, model, seeded_url):
    user = Chatter(live_url, city="Pune")
    model.answers = ["Hello!"]
    user.say("hi")
    run_sql(
        seeded_url,
        """UPDATE conversations SET state = state || '{"busy_until": "2999"}'""",
    )
    assert user.say("hi", status=409)["code"] == "CONVERSATION_BUSY"


def test_empty_messages_are_refused(live_url):
    assert Chatter(live_url).say("  ", status=422)["code"] == "VALIDATION_ERROR"
