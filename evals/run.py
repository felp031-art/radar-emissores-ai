"""Scores the assistant on evals/cases.json.

Expected figures are not typed by hand: each one is read from the base through the same
tool, so the set stays right when the data is refreshed.

    python -m evals.run              # needs ANTHROPIC_API_KEY
    python -m evals.run --only basel-itau
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from assistant.agent import MODEL, Answer, ask
from assistant.grounding import figures
from assistant.tools import run

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


def score(case: dict, answer: Answer) -> list[str]:
    """Reasons the case failed. Empty means it passed."""
    problems = []
    text = answer.text.casefold()
    if not answer.grounded:
        problems.append(f"figures without a source: {answer.unsupported}")
    if case.get("tool") and case["tool"] not in {t["name"] for t in answer.tools if not t["error"]}:
        problems.append(f"did not use {case['tool']}")
    if "expect" in case:
        expect = case["expect"]
        value = run(expect["call"], expect["args"])[expect["field"]]
        if not any(abs(abs(value) - abs(v)) <= tolerance * 1.0001 for _, v, tolerance in figures(answer.text)):
            problems.append(f"expected {value}")
    problems += [f"missing {word!r}" for word in case.get("mentions", []) if word.casefold() not in text]
    problems += [f"said {word!r}" for word in case.get("forbid", []) if word.casefold() in text]
    if case.get("forbid_figures") and figures(answer.text):
        problems.append("gave a figure it cannot have")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--only")
    args = parser.parse_args()
    cases = [c for c in CASES if args.only in (None, c["id"])]
    passed = tokens_in = tokens_out = 0
    for case in cases:
        answer = ask(case["question"], model=args.model)
        problems = score(case, answer)
        passed += not problems
        tokens_in += answer.input_tokens
        tokens_out += answer.output_tokens
        print(f"{'PASS' if not problems else 'FAIL'}  {case['id']:<22} {answer.seconds:>5}s  {'; '.join(problems)}")
    print(f"\n{passed}/{len(cases)} passed with {args.model}, {tokens_in} tokens in, {tokens_out} out")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
