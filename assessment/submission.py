"""Skill 1 - submission analysis: load a submission, split it by question, classify the answers."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from .models import AssignmentInfo, Rubric, Submission
from .text import normalize_markdown, split_paragraphs, split_sentences, word_count

_Q_HEAD = re.compile(r"^#{1,3}\s*Question\s*(\d+)\b.*$", re.I | re.M)
_CALC_MARKERS = re.compile(r"[=\u2248\u221a\u00d7]|\u20b9\s*\d|\d\s*[x*/]\s*\d")
BRIEF_WORDS = 60   # theory/case answers shorter than this are flagged "brief"


def student_id_from_path(path: Path) -> str:
    m = re.match(r"student_submission_(.+)$", path.stem, re.I)
    return f"Student {m.group(1)}" if m else path.stem


def short_id(student_id: str) -> str:
    """'Student A' -> 'A' (used in output filenames: rubric_evaluation_student_A.md)."""
    return re.sub(r"^Student\s+", "", student_id).strip() or student_id


def load_submission(path: str | Path) -> Submission:
    path = Path(path)
    raw = path.read_text(encoding="utf-8")
    text = normalize_markdown(raw)
    heads = list(_Q_HEAD.finditer(text))
    answers: Dict[int, str] = {}
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[m.end():end].strip()
        n = int(m.group(1))
        answers[n] = (answers[n] + "\n\n" + body) if n in answers else body
    return Submission(student_id=student_id_from_path(path), path=str(path), raw=raw, text=text, answers=answers)


def _classify(answer: str, prompt: str) -> str:
    calc_lines = [ln for ln in answer.split("\n") if _CALC_MARKERS.search(ln)]
    prose = [s for s in split_sentences(answer) if not _CALC_MARKERS.search(s) and len(s.split()) >= 6]
    is_case = bool(re.search(r"\bOption\s+[A-Z]\b", prompt))
    if len(calc_lines) >= 3 and len(prose) >= 3:
        return "mixed"
    if len(calc_lines) >= 3:
        return "numerical"
    return "case-based" if is_case else "theoretical"


def analyze_submission(sub: Submission, rubric: Rubric, info: AssignmentInfo) -> Dict[str, Any]:
    """Structure/answer-type/ambiguity analysis. Pure and deterministic."""
    qs: List[Dict[str, Any]] = []
    for q in rubric.questions:
        ans = sub.answers.get(q.number, "")
        wc = word_count(ans)
        a_type = _classify(ans, q.prompt) if ans else "other"
        flags: List[str] = []
        if not ans:
            status = "Missing"
            flags.append("No answer found for this question.")
        elif a_type in ("theoretical", "case-based", "analytical") and wc < BRIEF_WORDS:
            status = "Answered (brief)"
        else:
            status = "Answered"
        needs_numeric = bool(ans) and q.number == info.eoq_question
        qs.append({
            "number": q.number, "title": q.title, "status": status, "answer_type": a_type,
            "words": wc, "paragraphs": len(split_paragraphs(ans)),
            "numerical_verification_required": needs_numeric, "flags": flags,
        })
    known = {q.number for q in rubric.questions}
    extra = sorted(set(sub.answers) - known)
    return {
        "student_id": sub.student_id,
        "questions": qs,
        "detected": sorted(set(sub.answers) & known),
        "missing": [q["number"] for q in qs if q["status"] == "Missing"],
        "unexpected_questions": extra,
        "needs_numerical_verification": any(q["numerical_verification_required"] for q in qs),
    }
