#!/usr/bin/env python3
"""Question-bank integrity check.

Flags:
- copies of the bank that are not identical
- a bank that is not exactly 1,272 questions with ids 1..1272
- duplicate stems whose correct-answer text disagrees, unless the group is
  listed in scripts/reviewed_duplicate_stems.json
- identical stem + identical options with different keyed letters
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANK_PATHS = [
    ROOT / "RulesOfTheRoad" / "RulesOfTheRoad" / "questions.json",
    ROOT / "ror-claude-code-package" / "data" / "questions.json",
]
HTML_PATH = ROOT / "ror-study-app.html"
REVIEWED_PATH = ROOT / "scripts" / "reviewed_duplicate_stems.json"
EXPECTED_COUNT = 1272


def load_json_bank(path: Path) -> list[dict]:
    return json.loads(path.read_text())


def load_html_bank(path: Path) -> list[dict]:
    html = path.read_text()
    match = re.search(r"const Q=(\[.*?\]);</script>", html)
    if not match:
        raise SystemExit(f"Could not find embedded question bank in {path}")
    return json.loads(match.group(1))


def correct_text(question: dict) -> str:
    return question[question["ans"].lower()]


def option_tuple(question: dict) -> tuple[str, str, str, str]:
    return (question["a"], question["b"], question["c"], question["d"])


def main() -> int:
    errors: list[str] = []

    banks = {str(path.relative_to(ROOT)): load_json_bank(path) for path in BANK_PATHS}
    banks["ror-study-app.html (embedded Q)"] = load_html_bank(HTML_PATH)

    reference_name, reference = next(iter(banks.items()))
    for name, bank in banks.items():
        if bank != reference:
            errors.append(f"Bank copy differs from {reference_name}: {name}")

    questions = reference
    if len(questions) != EXPECTED_COUNT:
        errors.append(f"Expected {EXPECTED_COUNT} questions, found {len(questions)}")

    ids = [q["id"] for q in questions]
    if ids != list(range(1, EXPECTED_COUNT + 1)):
        errors.append("Question ids are not the stable sequence 1..1272")

    for q in questions:
        if q.get("ans") not in {"A", "B", "C", "D"}:
            errors.append(f"Q{q.get('id')} has invalid answer key {q.get('ans')!r}")
            continue
        if not correct_text(q):
            errors.append(f"Q{q['id']} keyed answer text is empty")

    reviewed = json.loads(REVIEWED_PATH.read_text())
    reviewed_conflicts = {
        tuple(group["ids"]): group for group in reviewed.get("conflict_groups", [])
    }

    by_stem: dict[str, list[dict]] = defaultdict(list)
    for q in questions:
        by_stem[q["q"]].append(q)

    found_conflict_ids: set[tuple[int, ...]] = set()
    for stem, group in by_stem.items():
        if len(group) < 2:
            continue
        ids_tuple = tuple(q["id"] for q in group)
        answers = {correct_text(q) for q in group}
        option_sets = {option_tuple(q) for q in group}
        keyed_letters = {q["ans"] for q in group}

        if len(option_sets) == 1 and len(keyed_letters) > 1:
            errors.append(
                "Identical stem and options with different keys: "
                + ", ".join(f"#{q['id']}={q['ans']}" for q in group)
            )

        if len(answers) > 1:
            found_conflict_ids.add(ids_tuple)
            reviewed_group = reviewed_conflicts.get(ids_tuple)
            if reviewed_group is None:
                preview = stem.replace("\n", " ")[:90]
                errors.append(
                    "Unreviewed duplicate stem with conflicting keys: "
                    f"ids={list(ids_tuple)} stem={preview!r}"
                )
            else:
                expected = {
                    item["id"]: item["ans"] for item in reviewed_group.get("keys", [])
                }
                actual = {q["id"]: q["ans"] for q in group}
                if expected and expected != actual:
                    errors.append(
                        "Reviewed conflict group keys changed: "
                        f"ids={list(ids_tuple)} expected={expected} actual={actual}"
                    )

    stale = set(reviewed_conflicts) - found_conflict_ids
    for ids_tuple in sorted(stale):
        errors.append(
            "Reviewed conflict group is no longer a conflicting duplicate stem: "
            f"ids={list(ids_tuple)}"
        )

    if errors:
        print("Question-bank integrity check FAILED")
        for error in errors:
            print(f"- {error}")
        return 1

    duplicate_groups = sum(1 for group in by_stem.values() if len(group) > 1)
    print("Question-bank integrity check passed")
    print(f"- copies identical: {len(banks)}")
    print(f"- questions: {len(questions)}")
    print(f"- duplicate-stem groups: {duplicate_groups}")
    print(f"- reviewed conflicting-key groups: {len(reviewed_conflicts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
