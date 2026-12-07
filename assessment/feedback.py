"""Skill 5 - student-facing feedback. Built only from the validated evaluation (no new judgements)."""
from __future__ import annotations

from typing import List

from .models import AssignmentInfo, Rubric, StudentEvaluation

STRONG = 0.8


def _short(s: str, n: int = 160) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "\u2026"


def generate_feedback(ev: StudentEvaluation, rubric: Rubric, info: AssignmentInfo) -> str:
    strengths: List[str] = []
    per_q: List[str] = []
    gaps = []

    for q in rubric.questions:
        rs = [r for r in ev.results if r.qnum == q.number]
        good = [r for r in rs if r.max_marks and r.score / r.max_marks >= STRONG]
        weak = [r for r in rs if r not in good]
        got, mx = sum(r.score for r in rs), sum(r.max_marks for r in rs)
        lines = [f"### Question {q.number}: {q.title} ({got}/{mx})"]
        if good:
            lines.append("- **What went well**: " + "; ".join(r.name for r in good) + ".")
            for r in good[:2]:
                if r.evidence:
                    strengths.append(f"**Q{q.number} \u2013 {r.name}**: e.g. \u201c{_short(r.evidence[0], 120)}\u201d")
        for r in weak:
            gaps.append((r.score / r.max_marks if r.max_marks else 0, q.number, r))
            crit = next(c for c in rubric.criteria() if c.cid == r.cid)
            expect = crit.bands[0].description if crit.bands else crit.description
            bits = []
            if r.missing:
                bits.append("not found in your answer: " + ", ".join(r.missing))
            if expect:
                bits.append("the rubric looks for: " + _short(expect, 140))
            for iss in r.issues:
                if "Consequential" in iss or "discrepancy" in iss.lower() or "incorrect" in iss.lower():
                    bits.append(iss.rstrip("."))
            line = f"{r.name} ({r.score}/{r.max_marks}) \u2013 " + "; ".join(bits) if bits else f"{r.name} ({r.score}/{r.max_marks})"
            lines.append(f"- **To improve**: {line}")
        per_q.append("\n".join(lines))

    steps: List[str] = []
    v = ev.verification
    if v and v["eoq"]["status"] == "FAIL":
        steps.append(
            f"Re-check your EOQ calculation: your value was {v['eoq']['student_eoq']:g} but \u221a(2DS/H) = {v['eoq']['expected_eoq']:g}. "
            "At the true EOQ the annual ordering cost equals the annual holding cost \u2013 use that as a built-in self-check.")
    elif v and v["status"] == "INCOMPLETE":
        steps.append("Show every part of the EOQ calculation (ordering cost, holding cost and total), with working.")
    for _, qn, r in sorted(gaps, key=lambda t: (t[0], t[1]))[:3]:
        if r.missing and not r.cid.startswith(f"Q{info.eoq_question}"):
            steps.append(f"Question {qn}: expand on {', '.join(r.missing[:2])}.")
    if not steps:
        steps.append("Keep this level of structure and justification in future assignments.")

    def bullets(xs, empty):
        return "\n".join(f"- {x}" for x in xs) if xs else f"- {empty}"

    return "\n".join([
        f"# Student Feedback Report: {ev.student_id}",
        "",
        f"**Course**: {info.subject}  ",
        f"**Assignment**: {info.title}  ",
        f"**Total (proposed)**: {ev.total}/{rubric.total}  ",
        "**Status**: Proposed evaluation \u2013 pending faculty approval. Marks may change after review.",
        "",
        "---",
        "",
        "## 1. Strengths",
        bullets(strengths[:4], "No criterion reached 80% of its marks yet; see the areas below for where to start."),
        "",
        "## 2. Question-by-question (strengths and areas to improve)",
        "",
        "\n\n".join(per_q),
        "",
        "## 3. Next steps",
        "\n".join(f"{i}. {s}" for i, s in enumerate(steps[:4], 1)),
        "",
    ])
