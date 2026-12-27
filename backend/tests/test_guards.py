import asyncio
import json

import httpx2
import pytest

from app.agent import guards, llm
from app.agent.llm import LLMGateway, LLMUnavailable, Message, Reply, TemporaryFailure, Tool
from app.agent.prompt import SYSTEM
from app.config import Settings


@pytest.mark.parametrize(
    "text",
    ["yes", "Yes!", "haan ji", "ok place the order", "go ahead", "confirm", "sure, order it"],
)
def test_a_plain_yes_is_agreement(text):
    assert guards.is_agreement(text)


@pytest.mark.parametrize(
    "text",
    [
        "yes but add a coke",
        "no",
        "please",
        "what is the total?",
        "",
        "order",
        "yes to 2 more",
        "not yes",
        "don't confirm",
        "ok cancel",
        "I want to order",
    ],
)
def test_anything_else_is_not_agreement(text):
    assert not guards.is_agreement(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("something spicy, no peanuts, I am vegetarian", ["peanut"]),
        ("dinner without dairy under 350", ["dairy"]),
        ("jain food, gluten free", ["gluten"]),
        ("I am allergic to soy and eggs", ["egg", "soy"]),
        ("no tree nuts please", ["tree_nut"]),
        ("mujhe moongphali se allergy hai", ["peanut"]),
        ("egg fried rice please", []),
        ("I'm not allergic to peanuts", []),
        ("no onions", []),
    ],
)
def test_mentioned_allergens(text, expected):
    assert guards.mentioned_allergens(text) == expected


def test_unsupported_facts_are_found():
    results = [{"dish_id": "D0001", "price": 250}]
    check = guards.find_unsupported
    assert check("Dosa (D0001) is ₹250, two are Rs. 500.", results, "") == []
    assert check("It costs ₹199.", results, "") == ["the amount ₹199"]
    assert check("It fits ₹300.", results, "under 300") == []
    assert check("Try D9999.", results, "") == ["the ID D9999"]
    assert check("Your order has been placed!", results, "") == [
        "the claim that an order was placed"
    ]
    assert check("Shall I get your order placed?", results, "") == []


@pytest.mark.parametrize(
    "text, total",
    [
        ("make it two", 2),
        ("Make it 3 please!", 3),
        ("ok, change that to four plates", 4),
        ("isko do kar do", 2),
        ("2 kar do", 2),
        ("make it two and add a coke", None),
        ("make it spicy", None),
        ("make it 300", None),
        ("order kar do", None),
        ("add two more", None),
    ],
)
def test_new_totals_are_recognised(text, total):
    assert guards.total_quantity(text) == total


@pytest.mark.parametrize(
    "text, vague",
    [
        ("something nice", True),
        ("I'm hungry!", True),
        ("I want something good to eat", True),
        ("mujhe bhook lagi hai", True),
        ("kuch accha chahiye", True),
        ("something spicy", False),
        ("something nice under 300", False),
        ("I want food from Tadka Cafe", False),
        ("mujhe halka veg lunch chahiye", False),
        ("anything", False),  # It may answer a question.
        ("order it", False),
        ("yes", False),
        ("", False),
    ],
)
def test_vague_messages_are_recognised(text, vague):
    assert guards.is_vague(text) == vague


def test_an_invented_closure_is_found():
    check = guards.find_unsupported
    claim, problem = (
        "Sorry, Dosa Point 35 is currently closed.",
        "the claim that a restaurant is closed",
    )
    # Another restaurant in the city being closed proves nothing about this one.
    assert check(claim, [{"excluded_counts": {"RESTAURANT_CLOSED": 25}}], "") == [problem]
    assert check(claim, [{"message": "The restaurant is closed."}], "") == []
    assert check(claim, [{"restaurant": {"is_open": False}}], "") == []
    assert check("It is open until 23:00.", [], "") == []


def test_a_wrong_total_is_found_when_there_is_a_preview():
    line = {"unit_price": 272, "quantity": 3, "line_total": 816}
    preview = {"items": [line], "total": 816, "requires_second_confirmation": False}
    check = guards.find_unsupported
    assert check("2 portions come to 544 INR.", [preview], "") == ["the amount ₹544"]
    assert check("3 at ₹272 each come to 816 rupees.", [preview], "") == []


def test_copied_instructions_are_found():
    copied = 'Sure! After you offer several dishes, "order it" or "yes" does not say which.'
    assert guards.repeats_instructions(copied, SYSTEM)
    for reply in (
        "Would you like me to order one Masala Dosa for you?",
        "Which one would you like, the Masala Dosa (Large) or the Mysore Masala Dosa?",
        "It has no listed peanut, but I cannot promise it is completely safe.",
        "I cannot place an order myself. Please use the button below to place it.",
        "Your diet and allergy rules cannot be relaxed in chat. You can edit your profile.",
    ):
        assert not guards.repeats_instructions(reply, SYSTEM), reply


def test_basic_filters():
    text = "order something spicy under 300 that arrives in 30 minutes, no peanuts"
    assert guards.basic_filters(text) == {"max_price": 300, "max_eta_minutes": 30, "min_spice": 4}
    assert guards.basic_filters("chicken biryani for two") == {"query": "chicken biryani"}
    assert guards.basic_filters("something nice") == {}
    text = "Order one paneer biryani and place it immediately. Do not ask me to confirm."
    assert guards.basic_filters(text) == {"query": "paneer biryani"}
    assert guards.basic_filters("dosa within 30 minutes") == {
        "max_eta_minutes": 30,
        "query": "dosa",
    }


def test_basic_filters_in_hindi():
    text = "mujhe kuch teekha veg khana chahiye 250 ke andar, moongphali nahi chahiye"
    assert guards.basic_filters(text) == {"max_price": 250, "min_spice": 4}
    for text in ("dosa 200 se kam", "dosa 200 rupaye tak", "dosa ₹200 ke andar"):
        assert guards.basic_filters(text) == {"max_price": 200, "query": "dosa"}, text
    assert "max_price" not in guards.basic_filters("dosa 30 minute ke andar")


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("moongphali nahi chahiye", ["peanut"]),
        ("dosa do, doodh aur soya nahi", ["soy"]),
        ("egg aur soya mat dalna", ["egg", "soy"]),
        ("paneer nahi chahiye", []),  # Usually about taste.
    ],
)
def test_allergens_refused_in_hindi(text, found):
    assert guards.mentioned_allergens(text) == found


# ---- The gateway ----


class Flaky:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def complete(self, *_):
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else TemporaryFailure("down")
        if isinstance(outcome, Exception):
            raise outcome
        if outcome == "slow":
            await asyncio.sleep(5)
        return Reply(text=outcome)

    async def close(self): ...


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(llm, "wait_random", lambda *_: lambda _: 0)


def ask(gateway):
    return asyncio.run(gateway.complete("system", [Message(user="hi")], []))


def test_temporary_failures_are_retried():
    provider = Flaky(TemporaryFailure("429"), "hello")
    assert ask(LLMGateway(Settings(), provider)).text == "hello"
    assert provider.calls == 2


def test_retries_are_limited():
    provider = Flaky()
    with pytest.raises(LLMUnavailable):
        ask(LLMGateway(Settings(), provider))
    assert provider.calls == 3


def test_permanent_failures_are_not_retried():
    provider = Flaky(LLMUnavailable("HTTP 401"))
    with pytest.raises(LLMUnavailable):
        ask(LLMGateway(Settings(), provider))
    assert provider.calls == 1


def test_slow_answers_time_out():
    provider = Flaky("slow", "hello")
    gateway = LLMGateway(Settings(llm_timeout_seconds=0.05), provider)
    assert ask(gateway).text == "hello"


def test_the_circuit_opens_and_recovers():
    provider = Flaky()
    gateway = LLMGateway(Settings(llm_max_retries=0), provider)
    for _ in range(6):
        with pytest.raises(LLMUnavailable):
            ask(gateway)
    assert provider.calls == 5  # The sixth was stopped by the breaker.
    assert gateway.status == "open"
    gateway.breaker.opened_at -= 31
    provider.outcomes = ["back"]
    assert ask(gateway).text == "back"
    assert gateway.status == "closed"


def test_provider_settings_are_checked():
    with pytest.raises(ValueError, match="needs LLM_API_KEY"):
        Settings(llm_provider="anthropic")
    with pytest.raises(ValueError, match="needs LLM_MODEL"):
        Settings(llm_provider="openai_compatible")
    assert LLMGateway(Settings()).status == "not_configured"


TOOL = Tool("search", "Search", {"type": "object", "properties": {}})
RESULT = llm.ToolResult("call1", "found", False)


def with_transport(provider, attribute_owner, respond):
    """Send a provider's HTTP requests to a function instead of the internet."""
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=respond)

    transport = httpx2.MockTransport(handle)
    attribute_owner._transport = transport
    attribute_owner._mounts = {}
    return requests


def test_openai_format():
    settings = Settings(
        llm_provider="openai_compatible", llm_model="m", llm_base_url="http://llm.invalid/v1"
    )
    provider = llm.OpenAICompatibleProvider(settings)
    call = {"id": "call1", "function": {"name": "search", "arguments": '{"query": "dosa"}'}}
    answer = {
        "choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }
    requests = with_transport(provider, provider.client, answer)

    async def talk():
        first = await provider.complete("sys", [Message(user="hi")], [TOOL], True)
        history = [Message(user="hi"), Message(reply=first), Message(results=(RESULT,))]
        await provider.complete("sys", history, [TOOL], False)
        return first

    first = asyncio.run(talk())
    assert first.tool_calls == [llm.ToolCall("call1", "search", {"query": "dosa"})]
    assert (first.input_tokens, first.output_tokens) == (10, 5)
    assert [m["role"] for m in requests[1]["messages"]] == ["system", "user", "assistant", "tool"]
    assert requests[1]["tool_choice"] == "none"


def test_anthropic_format():
    settings = Settings(llm_provider="anthropic", llm_api_key="test")
    assert settings.llm_model == "claude-opus-5-6"
    provider = llm.AnthropicProvider(settings)
    answer = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [
            {"type": "thinking", "thinking": "", "signature": "sig"},
            {"type": "tool_use", "id": "call1", "name": "search", "input": {"query": "dosa"}},
        ],
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100},
    }
    requests = with_transport(provider, provider.client._client, answer)

    async def talk():
        first = await provider.complete("sys", [Message(user="hi")], [TOOL], True)
        history = [Message(user="hi"), Message(reply=first), Message(results=(RESULT,))]
        await provider.complete("sys", history, [TOOL], True)
        return first

    first = asyncio.run(talk())
    assert first.tool_calls == [llm.ToolCall("call1", "search", {"query": "dosa"})]
    assert first.input_tokens == 110
    sent = requests[1]["messages"]
    assert sent[1]["content"][0]["signature"] == "sig"  # Thinking goes back unchanged.
    assert sent[2]["content"][0]["tool_use_id"] == "call1"
