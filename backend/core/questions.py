"""Questions on requirements and the result and score computed from their answers (R2-4).

A question (library `RequirementNode.questions`, or the audit's own `local_questions`)::

    {"id": "mfa", "text": "Is MFA enforced?", "type": "single",
     "choices": [{"id": "yes", "label": "Yes", "result": "compliant", "score": 5},
                 {"id": "no", "label": "No", "result": "non_compliant", "score": 0}]}

`type` is `single` (one choice), `multiple` (any number of choices) or `text` (free text, no
choices). A choice may carry a `result` and a `score`.

Answers are `{question id: choice id | [choice ids] | text}`.

**Result.** It is computed when at least one choice of the requirement's questions carries a
result:

- While a question with results is unanswered, the result is `not_assessed`.
- Once all are answered, it is worked out from every result of every chosen choice:
  - all `not_applicable` → `not_applicable`;
  - only `compliant` and `not_applicable` → `compliant`;
  - only `non_compliant` and `not_applicable` → `non_compliant`;
  - anything else → `partially_compliant`.

**Score.** It is computed when at least one choice carries a score:

- Once every scored question is answered, the score is the sum of the chosen choices' scores
  (none chosen counts 0), kept within the audit's bounds.
- Until then, no score is given.
"""

from __future__ import annotations

import re
from typing import Any

TYPES = ("single", "multiple", "text")
RESULTS = ("compliant", "partially_compliant", "non_compliant", "not_applicable")
ID = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
MAX_QUESTIONS = 50
MAX_CHOICES = 20
MAX_TEXT = 2000


class QuestionError(ValueError):
    """The questions or answers are not valid; `messages` says why, one line each."""

    def __init__(self, messages: list[str]) -> None:
        super().__init__("; ".join(messages))
        self.messages = messages


def validate_questions(value: Any, taken: set[str] | None = None) -> list[dict[str, Any]]:
    """Check a list of questions and return it cleaned (known keys only). `taken`: ids already used."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise QuestionError(["Give a list of questions."])
    if len(value) > MAX_QUESTIONS:
        raise QuestionError([f"At most {MAX_QUESTIONS} questions."])
    errors: list[str] = []
    seen = set(taken or ())
    clean: list[dict[str, Any]] = []
    for n, q in enumerate(value, start=1):
        where = f"Question {n}"
        if not isinstance(q, dict):
            errors.append(f"{where}: give an object.")
            continue
        qid, text, kind = q.get("id"), q.get("text"), q.get("type")
        if not isinstance(qid, str) or not ID.match(qid):
            errors.append(f"{where}: the id must be 1-64 letters, digits or _ . : -")
        elif qid in seen:
            errors.append(f"{where}: the id {qid} is used twice.")
        else:
            seen.add(qid)
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
            errors.append(f"{where}: the text is required (at most {MAX_TEXT} characters).")
        if kind not in TYPES:
            errors.append(f"{where}: the type must be single, multiple or text.")
        choices = q.get("choices") or []
        out: dict[str, Any] = {"id": qid, "text": (text or "").strip(), "type": kind}
        if kind == "text":
            if choices:
                errors.append(f"{where}: a text question has no choices.")
        elif kind in ("single", "multiple"):
            if not isinstance(choices, list) or not 2 <= len(choices) <= MAX_CHOICES:
                errors.append(f"{where}: give 2 to {MAX_CHOICES} choices.")
                choices = []
            ids: set[str] = set()
            out["choices"] = []
            for c in choices:
                if not isinstance(c, dict):
                    errors.append(f"{where}: each choice is an object.")
                    continue
                cid, label = c.get("id"), c.get("label")
                if not isinstance(cid, str) or not ID.match(cid) or cid in ids:
                    errors.append(f"{where}: each choice needs its own id.")
                    continue
                ids.add(cid)
                if not isinstance(label, str) or not label.strip() or len(label) > 500:
                    errors.append(f"{where}: each choice needs a label (at most 500 characters).")
                choice: dict[str, Any] = {"id": cid, "label": (label or "").strip()}
                if c.get("result") not in (None, ""):
                    if c["result"] not in RESULTS:
                        errors.append(f"{where}: unknown result {c['result']}.")
                    choice["result"] = c["result"]
                if c.get("score") is not None:
                    if isinstance(c["score"], bool) or not isinstance(c["score"], int):
                        errors.append(f"{where}: a score is a whole number.")
                    choice["score"] = c["score"]
                out["choices"].append(choice)
        clean.append(out)
    if errors:
        raise QuestionError(errors)
    return clean


def validate_answers(questions: list[dict[str, Any]], value: Any) -> dict[str, Any]:
    """Check answers against the questions; empty answers are dropped."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise QuestionError(["Give the answers as an object of question id → answer."])
    by_id = {q["id"]: q for q in questions}
    errors: list[str] = []
    clean: dict[str, Any] = {}
    for qid, answer in value.items():
        q = by_id.get(qid)
        if q is None:
            errors.append(f"No question {qid} on this requirement.")
            continue
        if answer in (None, "", []):
            continue
        ids = {c["id"] for c in q.get("choices", [])}
        if q["type"] == "text":
            if not isinstance(answer, str) or len(answer) > MAX_TEXT:
                errors.append(f"{qid}: give text (at most {MAX_TEXT} characters).")
            else:
                clean[qid] = answer
        elif q["type"] == "single":
            if answer not in ids:
                errors.append(f"{qid}: choose one of {', '.join(sorted(ids))}.")
            else:
                clean[qid] = answer
        else:
            if not isinstance(answer, list) or not set(answer) <= ids:
                errors.append(f"{qid}: give a list of {', '.join(sorted(ids))}.")
            else:
                clean[qid] = [c["id"] for c in q["choices"] if c["id"] in set(answer)]
    if errors:
        raise QuestionError(errors)
    return clean


def _chosen(q: dict[str, Any], answer: Any) -> list[dict[str, Any]]:
    if answer is None:
        return []
    picked = {answer} if isinstance(answer, str) else set(answer)
    return [c for c in q.get("choices", []) if c["id"] in picked]


def computes_result(questions: list[dict[str, Any]]) -> bool:
    return any("result" in c for q in questions for c in q.get("choices", []))


def computes_score(questions: list[dict[str, Any]]) -> bool:
    return any("score" in c for q in questions for c in q.get("choices", []))


def compute(
    questions: list[dict[str, Any]], answers: dict[str, Any], min_score: int, max_score: int
) -> tuple[str | None, int | None]:
    """(result, score) from the answers; None where the questions do not compute that value.

    A result is `not_assessed` and a score `None` until every question bearing them is answered.
    """
    result: str | None = None
    if computes_result(questions):
        bearing = [q for q in questions if any("result" in c for c in q.get("choices", []))]
        if any(answers.get(q["id"]) in (None, "", []) for q in bearing):
            result = "not_assessed"
        else:
            found = {c["result"] for q in bearing for c in _chosen(q, answers.get(q["id"])) if "result" in c}
            if not found or found == {"not_applicable"}:
                # A multiple-choice answer whose choices carry no result counts as not applicable.
                result = "not_applicable"
            elif found <= {"compliant", "not_applicable"}:
                result = "compliant"
            elif found <= {"non_compliant", "not_applicable"}:
                result = "non_compliant"
            else:
                result = "partially_compliant"
    score: int | None = None
    if computes_score(questions):
        scored = [q for q in questions if any("score" in c for c in q.get("choices", []))]
        if all(answers.get(q["id"]) not in (None, "", []) for q in scored):
            total = sum(c.get("score", 0) for q in scored for c in _chosen(q, answers.get(q["id"])))
            score = max(min_score, min(max_score, total))
    return result, score


def describe(questions: list[dict[str, Any]], answers: dict[str, Any] | None) -> str:
    """The answers as one line of text (exports): `Is MFA enforced? Yes; Notes: …`."""
    parts = []
    for q in questions:
        a = (answers or {}).get(q["id"])
        if a in (None, "", []):
            continue
        if q["type"] == "text":
            parts.append(f"{q['text']} {a}")
        else:
            parts.append(f"{q['text']} {', '.join(c['label'] for c in _chosen(q, a))}")
    return "; ".join(parts)
