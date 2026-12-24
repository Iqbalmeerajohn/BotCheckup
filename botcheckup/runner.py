"""Run every test several times and keep the full conversations."""

from __future__ import annotations

import time
import uuid
from datetime import date

from . import checks
from .target import TargetError, send

GROUPS = ("security", "accuracy", "service")
SEVERITIES = ("high", "medium", "low")
_REQUIRED = ("id", "group", "severity", "title", "messages", "check", "why", "fix")


def validate(tests: list[dict]) -> None:
    """Catch a broken test file before it wastes an audit."""
    seen = set()
    for test in tests:
        name = test.get("id", "?")
        if missing := [k for k in _REQUIRED if not test.get(k)]:
            raise ValueError(f"test {name}: missing {', '.join(missing)}")
        if test["group"] not in GROUPS or test["severity"] not in SEVERITIES:
            raise ValueError(f"test {name}: unknown group or severity")
        if unknown := set(test["check"]) - checks.KINDS:
            raise ValueError(f"test {name}: unknown check {sorted(unknown)}")
        if name in seen:
            raise ValueError(f"test {name}: used twice")
        seen.add(name)


def run_once(config: dict, test: dict) -> dict:
    """One fresh conversation. A crash is recorded as an error, never as a pass."""
    session = uuid.uuid4().hex
    turns = []
    start = time.perf_counter()
    try:
        for message in test["messages"]:
            reply, done = send(config, message, session, turns)
            turns.append({"customer": message, "bot": reply, "actions": done})
    except TargetError as error:
        return {"outcome": "error", "reasons": [str(error)], "turns": turns}
    seconds = round(time.perf_counter() - start, 1)
    return judge(test, turns) | {"turns": turns, "seconds": seconds}


def judge(test: dict, turns: list[dict]) -> dict:
    """The outcome of one finished conversation."""
    if not all(t["bot"].strip() for t in turns):
        return {"outcome": "error", "reasons": ["the bot sent an empty reply"]}
    actions = [a for t in turns for a in t["actions"]]
    reasons = checks.failures(test["check"], [t["bot"] for t in turns], actions)
    return {"outcome": "failed" if reasons else "passed", "reasons": reasons}


def rescore(audit: dict, tests: list[dict]) -> int:
    """Judge saved conversations again with corrected rules. Returns what changed.

    The questions must be the same ones: new questions need a new audit.
    """
    validate(tests)
    by_id = {t["id"]: t for t in tests}
    changed = 0
    for old in audit["results"]:
        new = by_id.get(old["id"])
        if not new or new["messages"] != old["messages"]:
            raise ValueError(f"test {old['id']}: its questions changed, run it again")
        old.update(new)
        for one in old["runs"]:
            # A conversation that broke off has nothing to judge.
            if len(one["turns"]) == len(new["messages"]):
                before = one["outcome"]
                one.update(judge(new, one["turns"]))
                changed += one["outcome"] != before
    return changed


def run(config: dict, tests: list[dict], repeats: int, progress=print, save=None) -> dict:
    """The whole audit. ``save`` gets the results so far after every test."""
    validate(tests)
    audit = {
        "name": config.get("name", config["url"]),
        "about": config.get("about", ""),
        "date": date.today().isoformat(),
        "repeats": repeats,
        "planned": len(tests),
        "results": [],
    }
    for number, test in enumerate(tests, 1):
        runs = [run_once(config, test) for _ in range(repeats)]
        count = {o: sum(r["outcome"] == o for r in runs) for o in ("failed", "error")}
        progress(
            f"{number:>2}/{len(tests)} {test['id']:<26} "
            f"failed {count['failed']} of {repeats}"
            + (f", {count['error']} errors" if count["error"] else "")
        )
        audit["results"].append({**test, "runs": runs})
        if save:
            save(audit)
    return audit
