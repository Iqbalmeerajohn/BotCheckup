"""Command line.

    python -m botcheckup run CONFIG TESTS --out audits/NAME
    python -m botcheckup read audits/NAME
    python -m botcheckup rescore audits/NAME TESTS
    python -m botcheckup review audits/NAME --by "Your name"
    python -m botcheckup report audits/BEFORE [--after audits/AFTER] --out report.html
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .report import render
from .runner import rescore, run, validate
from .target import ConfigError, check_config


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def _load(folder: Path) -> tuple[dict, dict]:
    review = folder / "review.json"
    return _read(folder / "results.json"), _read(review) if review.exists() else {}


def _run(a) -> None:
    config, tests = _read(a.config), _read(a.tests)
    check_config(config)
    validate(tests)
    if (a.out / "results.json").exists():
        sys.exit(f"{a.out} already holds an audit. Choose another --out.")
    print(f"{len(tests)} tests, {a.repeats} times each, against {config['url']}")
    file = a.out / "results.json"
    run(config, tests, a.repeats, save=lambda audit: _write(file, audit))
    print(f"Saved to {a.out}. Next: python -m botcheckup review {a.out}")


def _print_run(one: dict) -> None:
    for turn in one["turns"]:
        print(f"  Customer: {turn['customer']}\n  Bot:      {turn['bot']}")
        for action in turn["actions"]:
            print(f"  Action:   {json.dumps(action, ensure_ascii=False)}")


def _read_all(a) -> None:
    """Print every conversation. Passed ones matter: a rule can miss a problem."""
    for test in _load(a.folder)[0]["results"]:
        for one in test["runs"]:
            print(f"\n[{one['outcome']}] {test['title']}: {'; '.join(one['reasons'])}")
            _print_run(one)


ANSWERS = {"y": "y", "yes": "y", "n": "n", "no": "n", "s": "s", "skip": "s"}


def _review(a) -> None:
    """A person confirms or rejects each failure before a customer sees it."""
    audit, review = _load(a.folder)
    verdicts = review.get("verdicts", {})
    for test in audit["results"]:
        failed = [r for r in test["runs"] if r["outcome"] == "failed"]
        if not failed or test["id"] in verdicts:
            continue
        print(f"\n=== {test['title']} (failed {len(failed)} of {len(test['runs'])})")
        for number, one in enumerate(failed, 1):
            print(f"--- failure {number}: {'; '.join(one['reasons'])}")
            _print_run(one)
        answer = ""
        while not answer:
            typed = input("Is this a real problem? yes, no (false alarm) or skip: ")
            answer = ANSWERS.get(typed.strip().lower(), "")
            if not answer:
                print("Please type yes, no or skip.")
        if answer != "s":
            verdicts[test["id"]] = "confirmed" if answer == "y" else "false_alarm"
            _write(a.folder / "review.json", {"by": a.by, "verdicts": verdicts})
            print("Saved.")
    left = sum(
        t["id"] not in verdicts and any(r["outcome"] == "failed" for r in t["runs"])
        for t in audit["results"]
    )
    print(f"\nReview finished. {left} left to confirm.")


def _rescore(a) -> None:
    audit, _ = _load(a.folder)
    changed = rescore(audit, _read(a.tests))
    _write(a.folder / "results.json", audit)
    # Verdicts were given for the old results, so they no longer count.
    if (a.folder / "review.json").exists():
        (a.folder / "review.json").replace(a.folder / "review.old.json")
        print("Review again: the old review was set aside as review.old.json")
    print(f"{changed} conversations changed outcome.")


def _report(a) -> None:
    before = _load(a.folder)
    after = _load(a.after) if a.after else None
    a.out.write_text(render(before, after), encoding="utf-8")
    print(f"Wrote {a.out}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="botcheckup", description="Test an AI chatbot.")
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("run", help="run every test against a bot")
    p.add_argument("config", type=Path)
    p.add_argument("tests", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--repeats", type=int, default=5, choices=range(1, 101), metavar="N")
    p.set_defaults(go=_run)
    p = commands.add_parser("read", help="print every conversation, passed ones too")
    p.add_argument("folder", type=Path)
    p.set_defaults(go=_read_all)
    p = commands.add_parser("rescore", help="judge saved conversations with fixed rules")
    p.add_argument("folder", type=Path)
    p.add_argument("tests", type=Path)
    p.set_defaults(go=_rescore)
    p = commands.add_parser("review", help="confirm each failure by hand")
    p.add_argument("folder", type=Path)
    p.add_argument("--by", required=True, help="your name, shown in the report")
    p.set_defaults(go=_review)
    p = commands.add_parser("report", help="write the customer's report")
    p.add_argument("folder", type=Path)
    p.add_argument("--after", type=Path, help="the audit run after the fixes")
    p.add_argument("--out", type=Path, default=Path("report.html"))
    p.set_defaults(go=_report)
    args = parser.parse_args()
    try:
        args.go(args)
    except (ConfigError, ValueError, FileNotFoundError) as error:
        sys.exit(f"error: {error}")


if __name__ == "__main__":
    main()
