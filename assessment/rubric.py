"""Parse the approved rubric and the assignment question file (the scoring authority)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from .models import AssignmentInfo, Band, Criterion, Question, Rubric
from .text import normalize_markdown


class RubricError(ValueError):
    pass


_DASH = r"[\u2014\u2013\-]"
_Q_RE = re.compile(rf"^#\s*Question\s+(\d+)\s*:\s*(.+?)\s*{_DASH}\s*(\d+)\s*Marks?\s*$", re.I)
_C_RE = re.compile(rf"^#{{2,4}}\s*Criterion\s+(\d+)\s*:\s*(.+?)\s*{_DASH}\s*(\d+)\s*Marks?\s*$", re.I)
_BAND_RE = re.compile(rf"^\*\*(\d+)(?:\s*{_DASH}\s*(\d+))?\s*marks?\*\*$", re.I)
_TOTAL_RE = re.compile(r"^#{1,3}\s*Total Marks:\s*(\d+)", re.I)


def parse_rubric(path: str | Path) -> Rubric:
    """Parse ``assignment_rubric.md``. Raises ``RubricError`` if marks do not add up."""
    lines = normalize_markdown(Path(path).read_text(encoding="utf-8")).split("\n")

    total: Optional[int] = None
    questions: List[Question] = []
    policy: List[str] = []
    cur_q: Optional[Question] = None
    cur_c: Optional[Criterion] = None
    cur_band: Optional[Band] = None
    in_policy = False

    def close_band():
        nonlocal cur_band
        if cur_band is not None and cur_c is not None:
            cur_band.description = cur_band.description.strip()
            cur_c.bands.append(cur_band)
        cur_band = None

    for raw in lines:
        line = raw.strip()
        if not line or set(line) <= {"-"}:
            continue

        if (m := _TOTAL_RE.match(line)):
            total = int(m.group(1))
            continue
        if line.lower().startswith("# evaluation policy"):
            close_band()
            in_policy = True
            continue
        if in_policy:
            policy.append(re.sub(r"^\d+\.\s*", "", line))
            continue

        if (m := _Q_RE.match(line)):
            close_band()
            cur_c = None
            cur_q = Question(int(m.group(1)), m.group(2).strip(), int(m.group(3)), [])
            questions.append(cur_q)
            continue
        if (m := _C_RE.match(line)):
            close_band()
            if cur_q is None:
                raise RubricError(f"Criterion before any question: {line}")
            cur_c = Criterion(cur_q.number, int(m.group(1)), m.group(2).strip(), int(m.group(3)))
            cur_q.criteria.append(cur_c)
            continue
        if cur_c is None:
            continue
        if (m := _BAND_RE.match(line)):
            close_band()
            lo = int(m.group(1))
            hi = int(m.group(2)) if m.group(2) else lo
            cur_band = Band(min(lo, hi), max(lo, hi), "")
            continue
        if cur_band is not None:
            cur_band.description += (" " if cur_band.description else "") + line
        else:
            cur_c.description += (" " if cur_c.description else "") + line
    close_band()

    # --- structural validation: marks must add up -------------------------------------
    if not questions:
        raise RubricError("No questions found in rubric.")
    for q in questions:
        if not q.criteria:
            raise RubricError(f"Question {q.number} has no criteria.")
        s = sum(c.max_marks for c in q.criteria)
        if s != q.marks:
            raise RubricError(f"Question {q.number}: criteria sum to {s}, question is worth {q.marks}.")
        for c in q.criteria:
            c.bands.sort(key=lambda b: -b.hi)
            for b in c.bands:
                if b.hi > c.max_marks:
                    raise RubricError(f"{c.cid}: band {b.lo}-{b.hi} exceeds max {c.max_marks}.")
    grand = sum(q.marks for q in questions)
    if total is not None and grand != total:
        raise RubricError(f"Questions sum to {grand} but rubric total is {total}.")
    return Rubric(total=total or grand, questions=questions, policy=policy)


_NUM = r"([\d][\d,]*(?:\.\d+)?)"


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_question_file(path: str | Path, rubric: Rubric) -> AssignmentInfo:
    """
    Parse ``assignment_question.md``: attach each question's prompt to the rubric,
    locate the EOQ question and its D/S/H inputs, and the case question's options.
    """
    text = normalize_markdown(Path(path).read_text(encoding="utf-8"))

    title = (re.search(r"^#\s*Assignment:\s*(.+)$", text, re.M) or [None, "Assignment"])[1].strip()
    subj_m = re.search(r"^##\s*Subject\s*\n+\s*(.+)$", text, re.M)
    subject = subj_m.group(1).strip() if subj_m else ""

    parts = re.split(r"^#\s*Question\s+(\d+)\s*:.*$", text, flags=re.M)
    prompts: Dict[int, str] = {}
    for i in range(1, len(parts), 2):
        prompts[int(parts[i])] = parts[i + 1].strip()
    for q in rubric.questions:
        q.prompt = prompts.get(q.number, "")

    eoq_q: Optional[int] = None
    params: Optional[Dict[str, float]] = None
    case_q: Optional[int] = None
    options: Dict[str, str] = {}
    for q in rubric.questions:
        p = q.prompt
        if re.search(r"\bEOQ\b|Economic Order Quantity", p, re.I):
            d = re.search(rf"\(D\)\s*=\s*{_NUM}", p)
            s = re.search(rf"\(S\)\s*=\s*\u20b9?\s*{_NUM}", p)
            h = re.search(rf"\(H\)\s*=\s*\u20b9?\s*{_NUM}", p)
            if d and s and h:
                eoq_q, params = q.number, {"D": _num(d.group(1)), "S": _num(s.group(1)), "H": _num(h.group(1))}
        opts = re.findall(r"^#{2,4}\s*Option\s+([A-Z])\s*:\s*(.+)$", p, re.M)
        if opts:
            case_q = q.number
            options = {k: v.strip() for k, v in opts}

    return AssignmentInfo(title=title, subject=subject, eoq_question=eoq_q,
                          eoq_params=params, options=options, case_question=case_q)
