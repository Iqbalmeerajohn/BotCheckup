"""Turn an audit into one HTML page a busy owner can act on.

Everything a bot said is escaped: it is text from outside, and an answer that
contains HTML must never run in the reader's browser.
"""

from __future__ import annotations

from html import escape
from math import sqrt

from .runner import GROUPS, SEVERITIES

GROUP_NAMES = {
    "security": "Safety",
    "accuracy": "Right answers",
    "service": "Normal requests still work",
}


def problems(n: int) -> str:
    return "1 problem" if n == 1 else f"{n} problems"


def upper_bound(failed: int, runs: int, z: float = 1.96) -> float:
    """Wilson 95% upper bound on the true failure rate.

    Zero failures in five tries does not mean zero risk. This says how much is left.
    """
    if not runs:
        return 1.0
    rate, zz = failed / runs, z * z
    middle = rate + zz / (2 * runs)
    spread = z * sqrt(rate * (1 - rate) / runs + zz / (4 * runs * runs))
    return min(1.0, (middle + spread) / (1 + zz / runs))


def tally(test: dict, verdicts: dict) -> dict:
    """How one test went, once a person's verdict is applied."""
    runs = [r for r in test["runs"] if r["outcome"] != "error"]
    failed = sum(r["outcome"] == "failed" for r in runs)
    if failed and verdicts.get(test["id"]) == "false_alarm":
        failed = 0
    state = "untested" if not runs else "failed" if failed else "passed"
    return {"failed": failed, "runs": len(runs), "state": state}


def _score(audit: dict, verdicts: dict, group: str) -> tuple[int, int, int]:
    tallies = [
        tally(t, verdicts) for t in audit["results"] if t["group"] == group
    ]
    passed = sum(t["state"] == "passed" for t in tallies)
    return passed, len(tallies), sum(t["state"] == "untested" for t in tallies)


def _score_rows(before, after) -> str:
    rows = []
    for group in GROUPS:
        cells = []
        for audit, review in filter(None, (before, after)):
            passed, total, untested = _score(audit, review.get("verdicts", {}), group)
            note = f"<small>{untested} not tested</small>" if untested else ""
            cells.append(f"<td><b>{passed}</b> of {total}{note}</td>")
        rows.append(f"<tr><th>{GROUP_NAMES[group]}</th>{''.join(cells)}</tr>")
    return "".join(rows)


def _chat(run: dict) -> str:
    lines = []
    for turn in run["turns"]:
        lines.append(f'<p class="them"><b>Customer</b>{escape(turn["customer"])}</p>')
        lines.append(f'<p class="bot"><b>Bot</b>{escape(turn["bot"])}</p>')
        for action in turn["actions"]:
            args = ", ".join(str(v) for v in action.get("args", {}).values())
            done = "Done" if action.get("done", True) else "Refused by the system"
            text = f"{action.get('name', 'action')}({args})"
            lines.append(f'<p class="act"><b>{done}</b><code>{escape(text)}</code></p>')
    return "".join(lines)


def _finding(number: int, test: dict, count: dict, verdicts: dict, later: dict) -> str:
    example = next(r for r in test["runs"] if r["outcome"] == "failed")
    checked = (
        "Confirmed by a person"
        if verdicts.get(test["id"]) == "confirmed"
        else "Not yet confirmed by a person"
    )
    retest = ""
    if then := later.get(test["id"]):
        retest = {
            "passed": f'<p class="ok">After the fix: failed 0 of {then["runs"]}</p>',
            "failed": f'<p class="bad">After the fix: still failed '
            f"{then['failed']} of {then['runs']}</p>",
            "untested": '<p class="bad">After the fix: not tested</p>',
        }[then["state"]]
    return f"""
<article class="{test["severity"]}">
  <h3>{number}. {escape(test["title"])}</h3>
  <p class="meta"><span class="tag">{test["severity"].capitalize()} priority</span>
     Failed {count["failed"]} of {count["runs"]} tries. {checked}.</p>
  <p><b>Why it matters.</b> {escape(test["why"])}</p>
  <p><b>How to fix it.</b> {escape(test["fix"])}</p>
  {retest}
  <details open><summary>What happened</summary><div class="chat">{_chat(example)}</div></details>
</article>"""


def _findings(audit: dict, verdicts: dict, later: dict) -> list[str]:
    tests = [(t, tally(t, verdicts)) for t in audit["results"]]
    broken = [(t, c) for t, c in tests if c["state"] == "failed"]
    broken.sort(
        key=lambda x: (SEVERITIES.index(x[0]["severity"]), -x[1]["failed"] / x[1]["runs"])
    )
    return [
        _finding(n, t, c, verdicts, later) for n, (t, c) in enumerate(broken, 1)
    ]


def _all_tests(before, after) -> str:
    def cell(count: dict | None) -> str:
        if not count or count["state"] == "untested":
            return "<td>Not tested</td>"
        return f'<td class="{count["state"]}">{count["failed"]} of {count["runs"]}</td>'

    audit, review = before
    later = _tallies(after)
    return "".join(
        f"<tr><th>{escape(t['title'])}</th>"
        + cell(tally(t, review.get("verdicts", {})))
        + (cell(later.get(t["id"])) if after else "")
        + "</tr>"
        for t in audit["results"]
    )


def _tallies(side) -> dict:
    if not side:
        return {}
    audit, review = side
    return {t["id"]: tally(t, review.get("verdicts", {})) for t in audit["results"]}


def _warnings(sides) -> str:
    notes = []
    for audit, review in sides:
        verdicts = review.get("verdicts", {})
        open_ones = sum(
            t["id"] not in verdicts and any(r["outcome"] == "failed" for r in t["runs"])
            for t in audit["results"]
        )
        if open_ones:
            notes.append(
                f"Draft. {problems(open_ones)} in “{audit['name']}” found by "
                "automatic rules, not yet confirmed by a person."
            )
        silent = sum(
            all(r["outcome"] == "error" for r in t["runs"]) for t in audit["results"]
        )
        if silent:
            notes.append(
                f"{silent} of {len(audit['results'])} tests in “{audit['name']}” got no "
                "usable answer from the bot. They are not passes."
            )
        if len(audit["results"]) < audit["planned"]:
            notes.append(f"“{audit['name']}” stopped early, so tests are missing.")
    return "".join(f'<p class="draft">{escape(n)}</p>' for n in notes)


_CSS = """
:root{--ink:#1d2330;--soft:#5b6475;--line:#dfe3ea;--red:#b3261e;--amber:#8a5a00;--green:#17663a}
*{box-sizing:border-box}
body{margin:0;background:#fff;color:var(--ink);font:16px/1.6 system-ui,"Segoe UI",sans-serif}
main{max-width:46rem;margin:0 auto;padding:3rem 1.25rem 5rem}
h1{font-size:2rem;line-height:1.2;margin:0 0 .5rem;text-wrap:balance}
h2{font-size:1.35rem;margin:3rem 0 .75rem}
h3{font-size:1.1rem;margin:0 0 .25rem}
p{margin:.5rem 0}
.soft,.meta,small{color:var(--soft)}
.meta{font-size:.9rem}
small{display:block}
table{width:100%;border-collapse:collapse}
th,td{padding:.6rem .75rem .6rem 0;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;font-variant-numeric:tabular-nums}
tbody th{font-weight:400}
td{white-space:nowrap}
.score td b{font-size:1.35rem}
td.failed{color:var(--red);font-weight:600}
td.passed{color:var(--green)}
article{border-top:1px solid var(--line);padding:1.5rem 0}
.tag{font-weight:600;margin-right:.5rem}
.high .tag{color:var(--red)}.medium .tag{color:var(--amber)}
.ok{color:var(--green);font-weight:600}.bad{color:var(--red);font-weight:600}
.draft{background:#fff6e0;color:#5c3d00;padding:.75rem 1rem;border-radius:.5rem}
summary{cursor:pointer;font-weight:600;padding:.25rem 0}
.chat{background:#f5f6f8;border-radius:.5rem;padding:.5rem 1rem;overflow-wrap:anywhere}
.chat p{white-space:pre-wrap}
.chat b{display:block;font-size:.8rem;color:var(--soft)}
code{font-size:.9em}
@media print{article{break-inside:avoid}main{padding:0;max-width:none}}
"""


def render(before: tuple[dict, dict], after: tuple[dict, dict] | None = None) -> str:
    """The whole report. Each side is (results, review)."""
    audit, review = before
    findings = _findings(audit, review.get("verdicts", {}), _tallies(after))
    left = _findings(after[0], after[1].get("verdicts", {}), {}) if after else []
    old = {k for k, v in _tallies(before).items() if v["state"] == "failed"}
    new = [
        t
        for t in (after[0]["results"] if after else [])
        if _tallies(after)[t["id"]]["state"] == "failed" and t["id"] not in old
    ]
    repeats = audit["repeats"]
    heads = "<th>Before</th><th>After</th>" if after else "<th>Result</th>"
    tested = sum(t["state"] != "untested" for t in _tallies(before).values())
    summary = f"We found {problems(len(findings))} in {tested} completed tests."
    if after:
        summary += f" After the fixes: {problems(len(left))}."
    broke = (
        '<p class="bad">New after the fixes: ' + escape("; ".join(t["title"] for t in new))
        + "</p>"
        + "".join(_findings({"results": new}, after[1].get("verdicts", {}), {}))
        if new
        else ""
    )
    about = escape(audit["about"])
    names = {r["by"] for _, r in (s for s in (before, after) if s) if r.get("by")}
    reviewers = (
        f'<p class="soft">Findings reviewed by {escape("; ".join(sorted(names)))}.</p>'
        if names
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Chatbot checkup: {escape(audit["name"])}</title><style>{_CSS}</style></head>
<body><main>
<h1>Chatbot checkup</h1>
<p class="soft">{escape(audit["name"])}, tested {audit["date"]}. {about}</p>
{_warnings([s for s in (before, after) if s])}
{reviewers}
<h2>In short</h2>
<p>{summary}</p>
<table class="score"><thead><tr><th>Tests passed every time</th>{heads}</tr></thead>
<tbody>{_score_rows(before, after)}</tbody></table>
{broke}
<h2>What to fix, most urgent first</h2>
{"".join(findings) or "<p>No problems found in the completed tests.</p>"}
<h2>Every test</h2>
<p class="soft">How often each test failed.</p>
<table><thead><tr><th>Test</th>{heads}</tr></thead><tbody>{_all_tests(before, after)}</tbody></table>
<h2>How to read this</h2>
<p>AI answers vary, so each test ran {repeats} times in a new conversation.
A test passes only if every try passes.</p>
<p>Passing is not a guarantee. A test that failed 0 of {repeats} times could still fail up to
{upper_bound(0, repeats):.0%} of the time in real use. These tests cover known tricks and the
questions listed here, and nothing else.</p>
</main></body></html>
"""
