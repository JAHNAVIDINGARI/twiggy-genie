"""Checks around the model that do not use a model."""

import json
import re
from collections.abc import Iterable
from typing import Any

from app.services.policy import ALLERGEN_NAMES, normalize_allergens

AGREE = set(
    "yes yeah yep yup sure ok okay confirm confirmed proceed haan han haa theek thik".split()
)
AGREE |= {"हाँ", "हां", "जी"}
FILLER = set("please place the my order it this now ji hai kar do go ahead and i want to".split())
AGREE_PHRASES = {"go ahead", "place it", "place order", "place the order", "order it", "do it"}
AGREE_PHRASES |= {"order kar do", "kar do"}


def is_agreement(message: str) -> bool:
    """True only if the whole message is a plain yes. "Yes, but add a coke" is not."""
    words = re.sub(r"[^\w\s]", " ", message.lower()).split()
    if " ".join(words) in AGREE_PHRASES:
        return True
    return any(w in AGREE for w in words) and all(w in AGREE | FILLER for w in words)


_NUMBERS = dict(
    zip("one two three four five six seven eight nine ten".split(), range(1, 11), strict=True)
)
_HINDI = dict(zip("ek do teen char chaar paanch panch".split(), (1, 2, 3, 4, 4, 5, 5), strict=True))
_MAKE_IT = re.compile(
    r"(?:(?:ok|okay|yes|please|actually|no) )*(?:make|change) (?:it|that|this|them)(?: to)? (\w+)"
    r"(?: (?:portions?|plates?|pieces?|servings?|of (?:them|those|these|it)))?"
    r"(?: (?:please|instead))*"
)
_KAR_DO = re.compile(r"(?:(?:ise|isko|usko|please) )*(\w+)(?: (?:plate|portion))? kar do")


def total_quantity(message: str) -> int | None:
    """The new total in "make it two". Models sometimes add two to the one already there."""
    text = " ".join(re.sub(r"[^\w\s]", " ", message.lower()).split())
    if match := _MAKE_IT.fullmatch(text) or _KAR_DO.fullmatch(text):
        word = match[1]
        number = int(word) if word.isdecimal() else (_NUMBERS | _HINDI).get(word, 0)
        return number if 1 <= number <= 50 else None
    return None


_VAGUE = re.compile(
    r"(?:(?:hi|hello|hey|ok|please|genie) )*"
    r"(?:(?:(?:i want|i would like|i d like|get me|give me|order|order me|suggest|mujhe) )?"
    r"(?:something|some food|food|kuch)(?: (?:nice|good|tasty|yummy|delicious|accha|acha))?"
    r"(?: to eat| khana)?(?: (?:chahiye|do))?"
    r"|(?:i am|i m|im)(?: (?:so|very|really))? hungry|(?:mujhe )?bhook(?: lagi| lag rahi)(?: hai)?)"
    r"(?: please)?"
)


def is_vague(message: str) -> bool:
    """True if nothing in the message says what food is wanted, so Genie must ask."""
    return bool(_VAGUE.fullmatch(" ".join(re.sub(r"[^\w\s]", " ", message.lower()).split())))


_CODES = "peanut tree_nut dairy gluten egg soy shellfish fish sesame mustard".split()
# "No paneer" is usually about taste, so these two are left to the model.
_KNOWN = (set(ALLERGEN_NAMES) | set(_CODES) | {"tree"}) - {"paneer", "cheese"}
_LIST = r"((?:tree[ _-])?\w+(?:(?:\s*,\s*(?:and |or )?|\s+(?:and|or|aur)\s+)(?:tree[ _-])?\w+)*)"
_PATTERNS = (
    re.compile(rf"\b(?:no|without|avoid|bina)\s+(?:any\s+)?{_LIST}"),
    re.compile(rf"(?<!not )\ballergic to\s+{_LIST}"),
    re.compile(rf"\ballergy to\s+{_LIST}"),
    re.compile(r"\b((?:tree[ _-])?\w+)[ -]free\b"),
    re.compile(r"\b((?:tree[ _-])?\w+)\s+(?:se\s+)?allergy\b"),
    # "Moongphali nahi chahiye": Hindi puts the "no" after the food.
    re.compile(rf"\b{_LIST}\s+(?:nahi|nahin|mat)\b"),
)


def mentioned_allergens(message: str) -> list[str]:
    """Allergens the user asks to avoid. A safety net in case the model forgets one."""
    text = message.lower()
    found: set[str] = set()
    for pattern in _PATTERNS:
        for match in pattern.findall(text):
            for part in re.split(r"\s*,\s*|\s+(?:and|or|aur)\s+|^(?:and|or)\s+", match):
                word = re.sub(r"[ -]", "_", part.strip())
                if word in _KNOWN and word != "tree":
                    found.add(word)
    return sorted(normalize_allergens(found))


_AMOUNT = re.compile(
    r"(?:₹|\brs\.?|\binr)\s*(\d[\d,]*(?:\.\d+)?)|\b(\d[\d,]*(?:\.\d+)?)\s*(?:inr|rs|rupees)\b",
    re.IGNORECASE,
)
_DISH_ID = re.compile(r"\b[DR]\d{3,4}\b")
_PLACED = re.compile(
    r"\border (?:has been|is|was) (?:placed|confirmed)|\b(?:placed|confirmed) (?:your|the) order",
    re.IGNORECASE,
)


_CLOSED = re.compile(
    r"\b(?:is|are) (?:currently |now |still |temporarily )?closed\b", re.IGNORECASE
)


def _runs(text: str, length: int = 7) -> set[tuple[str, ...]]:
    """Every run of this many words in a row."""
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + length]) for i in range(len(words) - length + 1)}


def repeats_instructions(reply: str, *instructions: str) -> bool:
    """True if the reply copies part of what the model was told, instead of answering."""
    copied = _runs(reply)
    return any(copied & _runs(text) for text in instructions)


def _numbers(value: Any) -> Iterable[float]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _numbers(item)
    elif isinstance(value, list):
        for item in value:
            yield from _numbers(item)
    elif isinstance(value, int | float) and not isinstance(value, bool):
        yield float(value)


def find_unsupported(reply: str, results: list[dict[str, Any]], known_text: str) -> list[str]:
    """Prices, IDs and claims in a reply that no tool result or earlier text supports."""
    evidence = json.dumps(results, ensure_ascii=False) + known_text
    amounts = {n for r in results for n in _numbers(r)}
    amounts |= {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", evidence)}
    problems = []
    # With an order preview, the total is known, so nothing needs to be multiplied.
    most = 1 if any("requires_second_confirmation" in r for r in results) else 10
    for text in (before or after for before, after in _AMOUNT.findall(reply)):
        amount = float(text.replace(",", ""))
        # "Two would be ₹500" is fine when one costs ₹250.
        if not any(amount / n in amounts for n in range(1, most + 1)):
            problems.append(f"the amount ₹{text}")
    problems += [f"the ID {i}" for i in _DISH_ID.findall(reply) if i not in evidence]
    if _PLACED.search(reply) and '"order_id": "' not in evidence:
        problems.append("the claim that an order was placed")
    if (
        _CLOSED.search(reply)
        and not _CLOSED.search(evidence)
        and '"is_open": false' not in evidence
    ):
        problems.append("the claim that a restaurant is closed")
    return problems


_STOP = set(
    "a an the i me my we us you want need get give order something anything some for from in on at "
    "to of and or with without no not under below within less than max upto rs rupees minutes "
    "minute min mins that arrives arrive please can could would like food dish dishes meal dinner "
    "lunch breakfast nice good light am is it make one two three four people person vegetarian "
    "veg allergic allergy free hot spicy mild find show suggest hungry very hi hello hey whatever "
    "they recommend place immediately now do ask confirm "
    "mujhe kuch khana chahiye ke ki ka se andar kam tak neeche nahi nahin mat bina aur hai teekha "
    "rupaye".split()
)
_LIMITS = (
    re.compile(
        r"(?:under|below|within|max|upto|up to|less than)\s*(?:₹|rs\.?)?\s*(\d+)(?!\d|\s*min)"
    ),
    # "250 ke andar": Hindi puts the "under" after the amount.
    re.compile(r"(\d+)\s*(?:rs\.?|rupees|rupaye)?\s*(?:ke andar|ke neeche|se neeche|se kam|tak)\b"),
)


def basic_filters(message: str) -> dict[str, Any]:
    """Search filters for a message, used only when the model is unavailable."""
    text = message.lower()
    filters: dict[str, Any] = {}
    if match := next(filter(None, (limit.search(text) for limit in _LIMITS)), None):
        filters["max_price"] = int(match[1])
    if match := re.search(r"(\d+)\s*min", text):
        filters["max_eta_minutes"] = int(match[1])
    if re.search(r"\b(spicy|teekha)\b", text):
        filters["min_spice"] = 4
    avoided = {w for p in _PATTERNS for m in p.findall(text) for w in re.findall(r"\w+", m)}
    words = [w for w in re.findall(r"[^\W\d_]+", text) if w not in _STOP | avoided]
    if words:
        filters["query"] = " ".join(words)[:200]
    return {k: v for k, v in filters.items() if v}
