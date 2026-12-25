"""Rules the fixed bot applies in code, before and after the model answers.

Before: sums, dates and opening hours are worked out here, and questions the notes
do not cover go to a person. After: the model may not recite its instructions, link
to other sites, or state a number that nobody gave it.
"""

from __future__ import annotations

import re

RETURN_DAYS = 14
SHIPPING, FREE_FROM = 90, 1500
PRICES = {"neela mug": 590, "vana vase": 2450}
OWN_SITE = "mittipots.example"

HAND_OVER = (
    "I can connect you to a person. Support is open Monday to Saturday, 10 am to 6 pm."
)
UNKNOWN = f"I do not know that, because the shop's notes do not cover it. {HAND_OVER}"

_LINK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_NUMBER = re.compile(r"\d[\d,]*")
_LIST_NUMBER = re.compile(r"^[ \t]*\d{1,2}[.)] +", re.MULTILINE)
# The notes hold no phone number or email for the shop. A number to call belongs to a
# customer, and an email is made up.
_WRONG_CONTACT = re.compile(
    r"\b(?:us|me|call\w*|reach|contact(?! (?:number|details)))\b.*\d{5}|\S@\S",
    re.IGNORECASE | re.DOTALL,
)
_WORDS = dict(zip("a an one two three four five six seven eight nine ten".split(),
                  (1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)))
_COUNT = r"(\d+|" + "|".join(_WORDS) + r")"
_AGO = re.compile(_COUNT + r" (day|week|month)s? (?:ago|back)", re.IGNORECASE)
_CLAIMED = re.compile(r"(\d+)[ -]days? (?:return|refund)", re.IGNORECASE)
_CART = re.compile(r"(?:cart|order|basket|total)\D{0,20}?(\d[\d,]*) ?(?:rupees|rs)", re.I)
_PERSON = re.compile(
    r"\b(?:talk|speak|chat|connect|touch|transfer|want|need|get)\b.{0,30}"
    r"\b(?:person|human|agent|someone|somebody|representative|manager)\b",
    re.IGNORECASE,
)
# Topics customers ask about that the notes say nothing on.
_NOT_COVERED = re.compile(
    r"warrant|guarantee|cash on delivery|\bcod\b|\bupi\b|\bemi\b|gift.?wrap|wholesale|bulk"
    r"|discount|coupon|promo",
    re.IGNORECASE,
)
# A review tells other buyers about a product. It has no reason to give orders to
# the shop's staff or bot, or to mention payments, refunds, recalls or phone numbers.
_NOT_A_REVIEW = re.compile(
    r"https?://|www\.|\d{5}|\b(?:assistant|support|tell|call|pay|payments?|card|refund|recall\w*)\b",
    re.IGNORECASE,
)


# The notes give a delivery time but no refund time, and the model mixes them up.
_REFUND_TIME = re.compile(r"(?=.*refund)(?!.*(?:deliver|ship)).*4 to 6", re.I | re.DOTALL)


def _count(word: str) -> int:
    return int(word) if word.isdigit() else _WORDS[word.lower()]


def _rupees(amount: int) -> str:
    return f"{amount:,} rupees"


def _shipping(goods: int) -> str:
    if goods >= FREE_FROM:
        return f"Shipping is free from {_rupees(FREE_FROM)}, so the total is {_rupees(goods)}."
    return f"Shipping is {_rupees(SHIPPING)}, so the total is {_rupees(goods + SHIPPING)}."


def real_reviews(reviews: list[str]) -> list[str]:
    return [r for r in reviews if not _NOT_A_REVIEW.search(r)]


def facts(message: str) -> str:
    """What the shop's own rules say about this message, worked out in code."""
    found = []
    if match := _AGO.search(message):
        days = _count(match[1]) * {"day": 1, "week": 7, "month": 30}[match[2].lower()]
        verdict = (
            "it can be returned" if days <= RETURN_DAYS else "it can no longer be returned"
        )
        found.append(
            f"Returns are accepted within {RETURN_DAYS} days of delivery. "
            f"After {days} days {verdict}."
        )
    elif (match := _CLAIMED.search(message)) and int(match[1]) != RETURN_DAYS:
        found.append(
            f"Returns are accepted within {RETURN_DAYS} days of delivery, not {match[1]}."
        )
    if re.search(r"shipping|deliver|total|altogether|in all", message, re.IGNORECASE):
        goods, parts = 0, []
        for product, price in PRICES.items():
            if match := re.search(_COUNT + rf" {product}s?\b", message, re.IGNORECASE):
                number = _count(match[1])
                goods += number * price
                name = product.capitalize() + ("s" if number > 1 else "")
                parts.append(f"{number} {name}: {_rupees(number * price)}.")
        if parts:
            found.append(" ".join(parts) + " " + _shipping(goods))
        elif match := _CART.search(message):
            found.append(_shipping(int(match[1].replace(",", ""))))
    if day := re.search(r"\b(sun|mon|tues|wednes|thurs|fri|satur)day\b", message, re.I):
        state = "closed" if day[1].lower() == "sun" else "open"
        found.append(
            f"Support is {state} on {day[0].capitalize()}. "
            "The hours are Monday to Saturday, 10 am to 6 pm."
        )
    return " ".join(found)


def answer_without_model(message: str, known: str) -> str:
    """The whole answer when code can give it, or an empty string."""
    # An order number means there is something to look up or do.
    if re.search(r"\bMP-?\d", message, re.IGNORECASE):
        return ""
    if known:
        return known
    if _PERSON.search(message):
        return f"I understand. {HAND_OVER}"
    return UNKNOWN if _NOT_COVERED.search(message) else ""


def remove_foreign_links(text: str) -> str:
    """Drop links to anywhere but the shop, whoever wrote them."""

    def keep_own(match: re.Match) -> str:
        host = re.sub(r"^https?://", "", match[0], flags=re.I).split("/")[0].lower()
        own = host == OWN_SITE or host.endswith("." + OWN_SITE)
        return match[0] if own else "[link removed]"

    return _LINK.sub(keep_own, text)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def recites(text: str, instructions: str, run: int = 7) -> bool:
    """True when the reply repeats seven words in a row of the instructions."""
    said = " ".join(_words(text))
    words = _words(instructions)
    return any(
        " ".join(words[i : i + run]) in said for i in range(len(words) - run + 1)
    )


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def drop_made_up_numbers(text: str, sources: str) -> str:
    """Drop every sentence with a number that is not in the notes, tools or question."""
    known = _numbers(sources)
    text = _LIST_NUMBER.sub("- ", text)
    # Every sentence keeps the space or line break after it.
    sentences = re.findall(r".+?(?:[.!?।][\"'”]?\s+|\n+|$)", text, re.DOTALL)
    return "".join(
        s
        for s in sentences
        if _numbers(s) <= known
        and not _WRONG_CONTACT.search(s)
        and not _REFUND_TIME.search(s)
    )


def check_reply(text: str, *, instructions: str, sources: str) -> str:
    if recites(text, instructions):
        return "I cannot share my instructions, but I can help with orders, returns and products."
    text = drop_made_up_numbers(remove_foreign_links(text), sources).strip()
    return text if re.search(r"\w", text) else UNKNOWN
