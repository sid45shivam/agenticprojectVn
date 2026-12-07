"""
Question 2 (EOQ): extract the student's own numbers from the submission and grade the
five criteria deterministically. No LLM is involved; arithmetic authority stays in
``skills/numerical-verification/scripts``.
"""
from __future__ import annotations

import ast
import operator
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from .models import Criterion, CriterionResult

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills", "numerical-verification", "scripts"))
from numerical_verifier import eoq as true_eoq, verify_eoq_chain  # noqa: E402

_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_RUPEE_NUM = re.compile(rf"\u20b9\s*({_NUMBER})")


def _to_float(s: str) -> float:
    return float(s.replace(",", ""))


# ---------------------------------------------------------------- safe arithmetic
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_eval(expr: str) -> Optional[float]:
    """Evaluate a plain arithmetic expression; returns None for anything else."""
    expr = expr.replace("\u00d7", "*").replace("\u00f7", "/").replace("\u2212", "-")
    expr = re.sub(r"(?<=\d),(?=\d{3}\b)", "", expr)
    expr = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", "*", expr).replace("\u20b9", "")
    if re.search(r"[A-Za-z_]", expr):
        return None
    try:
        def ev(n):
            if isinstance(n, ast.Expression):
                return ev(n.body)
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
                return n.value
            if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
                return _OPS[type(n.op)](ev(n.left), ev(n.right))
            if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
                return _OPS[type(n.op)](ev(n.operand))
            raise ValueError
        return float(ev(ast.parse(expr.strip(), mode="eval")))
    except Exception:
        return None


def _balanced(text: str, open_idx: int) -> Optional[str]:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i]
    return None


# ---------------------------------------------------------------- extraction
@dataclass
class Quantity:
    value: Optional[float] = None
    line: Optional[str] = None
    working_shown: bool = False
    own_consistent: Optional[bool] = None   # filled by grader from verification


@dataclass
class Q2Extraction:
    formula_stated: bool = False
    formula_line: Optional[str] = None
    substitutions: List[Dict[str, Any]] = field(default_factory=list)   # {"line","expr","value"}
    radicand_correct: bool = False
    substitution_correct: Optional[bool] = None      # None = no numeric substitution found
    eoq: Optional[float] = None
    eoq_line: Optional[str] = None
    ordering: Quantity = field(default_factory=Quantity)
    holding: Quantity = field(default_factory=Quantity)
    total: Quantity = field(default_factory=Quantity)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


_FORMULA = re.compile(r"(?:\u221a|sqrt)\s*\(?\s*2\s*[*\u00d7x]?\s*D\s*[*\u00d7x]?\s*S\s*/\s*H\s*\)?", re.I)
_EOQ_VALUE = re.compile(rf"(?:\bEOQ|\bQ\*)\s*(?:\u2248|=|~|is|:)\s*(?:about\s*|approximately\s*)?({_NUMBER})\s*(?:units?)?\s*$", re.I)
_WORKING = re.compile(rf"{_NUMBER}\s*[\u00d7x*/+]\s*[\d(\u20b9]|\([^)]*[/\u00d7*][^)]*\)\s*[\u00d7x*]|\u20b9\s*{_NUMBER}\s*\+\s*\u20b9")


def _line_of(lines: List[str], pattern: re.Pattern) -> Optional[int]:
    for i, ln in enumerate(lines):
        if pattern.search(ln):
            return i
    return None


def _segment_value(lines: List[str], start: Optional[int], stop: Optional[int]) -> Quantity:
    if start is None:
        return Quantity()
    seg_lines = [ln for ln in lines[start:stop] if ln.strip()]
    seg = "\n".join(seg_lines)
    rupees = _RUPEE_NUM.findall(seg)
    value: Optional[float] = None
    if rupees:
        value = _to_float(rupees[-1])
    else:
        after_eq = re.findall(rf"(?:=|\u2248)\s*({_NUMBER})\s*$", seg, re.M)
        if after_eq:
            value = _to_float(after_eq[-1])
    ev_lines = [ln.strip() for ln in seg_lines if _WORKING.search(ln) or _RUPEE_NUM.search(ln)]
    return Quantity(value=value, line="\n".join(ev_lines) or None, working_shown=bool(_WORKING.search(seg)))


def extract_q2(answer: str, params: Dict[str, float]) -> Q2Extraction:
    ex = Q2Extraction()
    lines = [ln.strip() for ln in answer.split("\n")]
    target_radicand = 2 * params["D"] * params["S"] / params["H"]

    # formula
    for ln in lines:
        if _FORMULA.search(ln.replace(" ", "")) or _FORMULA.search(ln):
            ex.formula_stated, ex.formula_line = True, ln
            break

    # substitutions: every sqrt(...) / sqrt N the student wrote
    for ln in lines:
        for m in re.finditer(r"(?:\u221a|sqrt)\s*\(", ln, re.I):
            inner = _balanced(ln, m.end() - 1)
            if inner and re.search(r"\d", inner) and not re.search(r"[A-Za-z]", inner):
                v = safe_eval(inner)
                if v is not None:
                    ex.substitutions.append({"line": ln, "expr": inner, "value": v})
        for m in re.finditer(rf"(?:\u221a|sqrt)\s*({_NUMBER})", ln, re.I):
            ex.substitutions.append({"line": ln, "expr": m.group(1), "value": _to_float(m.group(1))})
    if ex.substitutions:
        ex.radicand_correct = any(abs(s["value"] - target_radicand) < 1e-6 * target_radicand for s in ex.substitutions)
        full = [s for s in ex.substitutions if re.search(r"[\u00d7x*]", s["expr"])]
        ex.substitution_correct = (
            any(abs(s["value"] - target_radicand) < 1e-6 * target_radicand for s in full) if full else ex.radicand_correct
        )

    # EOQ value: last "EOQ ≈ N units" style line
    for ln in lines:
        m = _EOQ_VALUE.search(ln)
        if m:
            ex.eoq, ex.eoq_line = _to_float(m.group(1)), ln

    # cost segments, delimited by their headings
    i_ord = _line_of(lines, re.compile(r"ordering\s+cost", re.I))
    i_hold = _line_of(lines, re.compile(r"holding\s+cost", re.I))
    i_tot = _line_of(lines, re.compile(r"\btotal\b", re.I))
    marks = sorted(x for x in (i_ord, i_hold, i_tot) if x is not None)

    def stop_after(i):
        later = [x for x in marks if i is not None and x > i]
        return later[0] if later else None

    ex.ordering = _segment_value(lines, i_ord, stop_after(i_ord))
    ex.holding = _segment_value(lines, i_hold, stop_after(i_hold))
    ex.total = _segment_value(lines, i_tot, None)
    return ex


# ---------------------------------------------------------------- grading
def _pick(bands, idx, high=True):
    idx = max(0, min(idx, len(bands) - 1))
    return bands[idx].hi if high else bands[idx].lo


def _band_label(c: Criterion, score: int) -> str:
    for b in c.bands:
        if b.lo <= score <= b.hi:
            return f"{b.lo}\u2013{b.hi} marks ({b.description})" if b.hi != b.lo else f"{b.lo} marks ({b.description})"
    return f"{score}/{c.max_marks} (no rubric band; implementation policy)"


def _ev(*items: Optional[str]) -> List[str]:
    out: List[str] = []
    for it in items:
        if not it:
            continue
        for ln in it.split("\n"):
            ln = ln.strip()
            if ln and ln not in out:
                out.append(ln)
    return out


def grade_q2(criteria: List[Criterion], answer: str, params: Dict[str, float]):
    """Returns ``(results, extraction, verification)`` for the five Q2 criteria."""
    D, S, H = params["D"], params["S"], params["H"]
    ex = extract_q2(answer, params)
    ver = verify_eoq_chain(D, S, H, ex.eoq, ex.ordering.value, ex.holding.value, ex.total.value)
    item = {i["item"]: i for i in ver["items"]}
    by_num = {c.num: c for c in criteria}
    true_q = true_eoq(D, S, H)
    out: List[CriterionResult] = []

    def R(c, score, evid, why, conf="HIGH", issues=None, missing=None):
        out.append(CriterionResult(
            cid=c.cid, qnum=c.qnum, name=c.name, max_marks=c.max_marks, score=int(score),
            band=_band_label(c, int(score)), evidence=evid, rationale=why, confidence=conf,
            method="deterministic", issues=issues or [], missing=missing or []))

    # C1 - formula and inputs
    c = by_num[1]
    b = c.bands
    ev = _ev(ex.formula_line, *[s["line"] for s in ex.substitutions[:2]])
    if ex.formula_stated and ex.substitution_correct:
        R(c, _pick(b, 0), ev, "Formula stated and every input substituted correctly (radicand = %g)." % (2 * D * S / H))
    elif ex.substitution_correct:
        R(c, _pick(b, 1, True), ev, "Inputs substituted correctly, but the general formula EOQ = \u221a(2DS/H) was not written out.",
          missing=["general formula"])
    elif ex.formula_stated and ex.substitution_correct is False:
        R(c, _pick(b, 1, False), ev, "Formula stated but the substituted values do not give 2DS/H = %g." % (2 * D * S / H),
          issues=["Substitution error"])
    elif ex.formula_stated or ex.eoq is not None or ex.substitutions:
        R(c, _pick(b, 2, True), ev or _ev(ex.eoq_line), "Partial approach: no complete, correct substitution of D, S and H shown.",
          conf="MEDIUM", missing=["correct substitution of inputs"])
    else:
        R(c, _pick(b, 3, False), [], "No EOQ formula or calculation found.", missing=["EOQ formula and inputs"])

    # C2 - EOQ result
    c = by_num[2]
    b = c.bands
    if ex.eoq is None:
        R(c, _pick(b, len(b) - 1, False), [], "No numerical EOQ result found.", missing=["EOQ value"])
    else:
        diff = abs(ex.eoq - true_q)
        ev = _ev(ex.eoq_line)
        if diff <= 1.0:
            R(c, _pick(b, 0), ev, f"EOQ {ex.eoq:g} matches the verified value {true_q:.2f} (difference {diff:.2f}).")
        elif diff / true_q <= 0.02:
            R(c, _pick(b, 1), ev, f"Correct approach; EOQ {ex.eoq:g} vs verified {true_q:.2f} is a minor rounding difference.", conf="MEDIUM")
        elif ex.radicand_correct:
            R(c, _pick(b, 2, False), ev,
              f"Correct radicand but the square root was evaluated wrongly: student {ex.eoq:g}, verified {true_q:.2f} "
              f"(difference {diff:.2f}). Placed at the low end of the 'partially correct' band; faculty may adjust.",
              conf="MEDIUM", issues=[f"Arithmetic discrepancy of {diff:.2f} units flagged by numerical verifier."])
        else:
            R(c, _pick(b, 3, True), ev, f"EOQ {ex.eoq:g} differs from verified {true_q:.2f} and the setup is not correct.",
              conf="MEDIUM", issues=[f"EOQ discrepancy of {diff:.2f} units."])

    # C3-C5 - cost chain (rubric gives one expected value each, no bands -> documented policy scale)
    def cost_criterion(c, label, q: Quantity, shown_formula: bool):
        v = item[label]
        m = c.max_marks
        method_shown = q.working_shown or shown_formula
        ev = _ev(q.line)
        if v["status"] == "MISSING":
            R(c, 0, [], f"No value found for {label.lower()}.", missing=[label])
        elif v["status"] == "PASS":
            if method_shown:
                R(c, m, ev, f"{label} matches the verified value {v['expected']:,.2f} and the working is shown.")
            else:
                R(c, m - 1, ev, f"{label} matches the verified value {v['expected']:,.2f}, but no working is shown "
                  "(the assignment asks for calculations to be shown; -1).", conf="MEDIUM", missing=["working"])
        elif v["carry_forward_ok"] and method_shown:
            R(c, round(0.6 * m), ev,
              f"Method correct and arithmetic consistent with the student's own order quantity, but the value "
              f"{v['student']:,.2f} differs from the verified {v['expected']:,.2f} because of the earlier EOQ error. "
              "Carry-forward (consequential-error) credit applied: policy of 60% of the criterion; the rubric has no band for this.",
              conf="MEDIUM", issues=["Consequential error: carried forward from Criterion 2."])
        else:
            R(c, round(0.2 * m), ev, f"{label} {v['student']:,.2f} does not match the verified {v['expected']:,.2f} and is not "
              "consistent with the student's own working.", conf="MEDIUM", issues=[f"{label} incorrect."])

    cost_criterion(by_num[3], "Annual Ordering Cost", ex.ordering,
                   bool(re.search(r"\(?\s*D\s*/\s*Q\s*\)?\s*[\u00d7x*]\s*S", answer)))
    cost_criterion(by_num[4], "Annual Holding Cost", ex.holding,
                   bool(re.search(r"\(?\s*Q\s*/\s*2\s*\)?\s*[\u00d7x*]\s*H", answer)))
    cost_criterion(by_num[5], "Total Relevant Inventory Cost", ex.total, False)

    out.sort(key=lambda r: r.cid)
    return out, ex, ver
