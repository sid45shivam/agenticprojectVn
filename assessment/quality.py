"""
Skill 4 - quality control. Independent of whichever grader produced the marks: it re-checks the
output against the rubric, the submission text, the retrieved context and the verification scripts.
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional

from .models import CONFIDENCE_ORDER, AssignmentInfo, CriterionResult, QCCheck, QCReport, Rubric, Submission
from .text import quote_in_text

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills", "numerical-verification", "scripts")
sys.path.insert(0, _SCRIPTS)
from consistency_checker import check_score_consistency  # noqa: E402
from score_calculator import calculate_total_score  # noqa: E402


def _list(items: List[str], limit: int = 6) -> str:
    return "; ".join(items[:limit]) + (f"; (+{len(items) - limit} more)" if len(items) > limit else "")


def run_qc(
    results: List[CriterionResult],
    rubric: Rubric,
    submission: Submission,
    info: AssignmentInfo,
    verification: Optional[Dict[str, Any]],
    recommended_option: Optional[str],
    analysis: Optional[Dict[str, Any]] = None,
) -> QCReport:
    checks: List[QCCheck] = []
    reasons: List[str] = []
    crit = {c.cid: c for c in rubric.criteria()}
    by_cid: Dict[str, List[CriterionResult]] = {}
    for r in results:
        by_cid.setdefault(r.cid, []).append(r)

    # 1. rubric alignment ---------------------------------------------------------------
    missing = sorted(set(crit) - set(by_cid))
    extra = sorted(set(by_cid) - set(crit))
    dup = sorted(k for k, v in by_cid.items() if len(v) > 1)
    bad = [f"missing {_list(missing)}" if missing else "", f"unknown {_list(extra)}" if extra else "",
           f"duplicated {_list(dup)}" if dup else ""]
    bad = [b for b in bad if b]
    checks.append(QCCheck("1. Rubric alignment", "FAIL" if bad else "PASS",
                          "; ".join(bad) if bad else f"All {len(crit)} rubric criteria are scored exactly once."))

    # 2. evidence grounding -------------------------------------------------------------
    ungrounded, no_evidence = [], []
    for r in results:
        for q in r.evidence:
            if not quote_in_text(q, submission.text):
                ungrounded.append(f"{r.cid}: \u201c{q[:70]}\u201d")
        if r.score > 0 and not r.evidence and not r.ungraded:
            no_evidence.append(r.cid)
    msg = []
    if ungrounded:
        msg.append(f"quoted text NOT found in the submission \u2192 {_list(ungrounded)}")
    if no_evidence:
        msg.append(f"marks awarded without any evidence \u2192 {_list(no_evidence)}")
    checks.append(QCCheck("2. Evidence grounding", "FAIL" if msg else "PASS",
                          "; ".join(msg) if msg else "Every quoted excerpt is a verbatim fragment of the student's submission."))

    # 3. score limits and rubric bands --------------------------------------------------
    ordered = [r for r in results if r.cid in crit]
    cons = check_score_consistency([r.score for r in ordered], [crit[r.cid].max_marks for r in ordered])
    off_band = []
    for r in ordered:
        c = crit[r.cid]
        if c.bands and not r.ungraded and not any(b.lo <= r.score <= b.hi for b in c.bands):
            off_band.append(f"{r.cid}={r.score}")
    msg = list(cons["issues"]) + ([f"score outside every rubric band \u2192 {_list(off_band)}"] if off_band else [])
    checks.append(QCCheck("3. Score limits & rubric bands", "FAIL" if msg else "PASS",
                          "; ".join(msg) if msg else "All scores are within 0\u2013max and inside a defined rubric band."))

    # 4. total score --------------------------------------------------------------------
    total_calc = calculate_total_score([r.score for r in results])
    q_sum = sum(r.score for r in results)
    ok = total_calc["total_score"] == q_sum and q_sum <= rubric.total
    checks.append(QCCheck("4. Total score calculation", "PASS" if ok else "FAIL",
                          f"score_calculator.py total = {total_calc['total_score']} (max {rubric.total})."))

    # 5. numerical alignment ------------------------------------------------------------
    if verification is None:
        checks.append(QCCheck("5. Numerical verification alignment", "PASS", "No deterministic verifier applies to this assignment."))
    else:
        probs = []
        c2 = {r.cid: r for r in results}
        q = info.eoq_question
        c_eoq = crit.get(f"Q{q}C2")
        r_eoq = c2.get(f"Q{q}C2")
        if c_eoq and r_eoq and c_eoq.bands:
            top = c_eoq.bands[0].lo
            if verification["eoq"]["status"] == "FAIL" and r_eoq.score >= top:
                probs.append(f"EOQ failed verification but Q{q}C2 scored {r_eoq.score} (top band starts at {top})")
            if verification["eoq"]["status"] == "PASS" and r_eoq.score < top:
                probs.append(f"EOQ verified correct but Q{q}C2 scored only {r_eoq.score}")
        names = {"Annual Ordering Cost": 3, "Annual Holding Cost": 4, "Total Relevant Inventory Cost": 5}
        for it in verification["items"]:
            r = c2.get(f"Q{q}C{names[it['item']]}")
            if not r:
                continue
            if it["status"] == "FAIL" and r.score >= r.max_marks:
                probs.append(f"{it['item']} failed verification but received full marks")
            if it["status"] == "MISSING" and r.score > 0:
                probs.append(f"{it['item']} not found in the answer but scored {r.score}")
        checks.append(QCCheck("5. Numerical verification alignment", "FAIL" if probs else "PASS",
                              "; ".join(probs) if probs else
                              f"Marks are consistent with the deterministic verifier (overall: {verification['status']})."))

    # 6. citation integrity -------------------------------------------------------------
    bad_cites, limited = [], []
    for r in results:
        retrieved_ids = {c["id"] for c in r.retrieved}
        for cid in r.cited_ids:
            if cid not in retrieved_ids:
                bad_cites.append(f"{r.cid} cites {cid}")
        if r.method != "deterministic" and r.context_status != "AVAILABLE":
            limited.append(r.cid)
    graded_with_ctx = [r for r in results if r.context_status == "AVAILABLE"]
    if bad_cites:
        checks.append(QCCheck("6. Citation integrity", "FAIL", f"citations not among the retrieved chunks \u2192 {_list(bad_cites)}"))
    elif not graded_with_ctx:
        checks.append(QCCheck("6. Citation integrity", "FLAG",
                              "Context Limitation: no reference context was retrieved for any criterion; graded strictly against the "
                              "rubric (not penalised). No citations are claimed."))
    else:
        note = f" Context Limitation on: {_list(limited)}." if limited else ""
        checks.append(QCCheck("6. Citation integrity", "PASS",
                              "Every cited chunk id was actually retrieved for that criterion; no sources are invented." + note))

    # 7. contradictions -----------------------------------------------------------------
    contra = []
    for r in results:
        if r.ungraded:
            continue
        if r.score >= r.max_marks and r.missing and r.method != "deterministic":
            contra.append(f"{r.cid}: full marks but missing aspects ({_list(r.missing, 2)})")
        if not r.rationale.strip():
            contra.append(f"{r.cid}: no rationale")
        if r.score == 0 and r.evidence and r.method == "llm":
            contra.append(f"{r.cid}: zero marks despite quoted evidence")
    checks.append(QCCheck("7. Contradictions", "FAIL" if contra else "PASS",
                          "; ".join(contra) if contra else "No contradiction between scores, evidence and rationale."))

    # 8. alternative approaches ---------------------------------------------------------
    if recommended_option in ("UNLISTED", "UNCLEAR", "NONE"):
        label = {"UNLISTED": "an option that is not one of the listed alternatives", "UNCLEAR": "an unclear option",
                 "NONE": "no identifiable option"}[recommended_option]
        checks.append(QCCheck("8. Alternative valid approaches", "FLAG",
                              f"The case recommendation is {label}. The assignment permits well-justified alternatives, so it was "
                              "not penalised for that alone, but it needs faculty academic judgement."))
        reasons.append(f"Case recommendation is {label}.")
    else:
        checks.append(QCCheck("8. Alternative valid approaches", "PASS",
                              f"Recommendation is one of the listed options ({recommended_option})." if recommended_option else
                              "No option-based recommendation applies."))

    # 9. ambiguity / ungraded -----------------------------------------------------------
    ungraded = [r.cid for r in results if r.ungraded]
    low = [r.cid for r in results if r.confidence == "LOW" and not r.ungraded]
    amb = []
    if ungraded:
        amb.append(f"ungraded criteria \u2192 {_list(ungraded)}")
        reasons.append(f"Criteria could not be graded: {_list(ungraded)}.")
    if low:
        amb.append(f"low-confidence criteria \u2192 {_list(low)}")
        reasons.append(f"Low-confidence criteria: {_list(low)}.")
    if analysis:
        if analysis.get("missing"):
            amb.append(f"no answer for question(s) {analysis['missing']}")
        if analysis.get("unexpected_questions"):
            amb.append(f"answers to unknown question number(s) {analysis['unexpected_questions']} ignored")
    checks.append(QCCheck("9. Ambiguity check", "FLAG" if amb else "PASS",
                          "; ".join(amb) if amb else "No ambiguity flagged."))

    # 10. confidence & escalation -------------------------------------------------------
    failed = [c for c in checks if c.status == "FAIL"]
    if failed:
        reasons.insert(0, "QC failed: " + _list([c.item for c in failed]) + ".")
    conf = min((r.confidence for r in results), key=lambda c: CONFIDENCE_ORDER[c], default="LOW")
    if failed:
        conf = "LOW"
    escalate = bool(failed or conf == "LOW" or ungraded or recommended_option in ("UNLISTED", "UNCLEAR", "NONE"))
    status = "FAIL" if failed else "PASS"
    checks.append(QCCheck("10. Confidence & escalation", "FLAG" if escalate else "PASS",
                          f"Confidence {conf}; faculty escalation {'REQUIRED' if escalate else 'not required'}."))

    return QCReport(checks=checks, status=status, confidence=conf, escalate=escalate, reasons=reasons,
                    script_outputs={"consistency_checker": cons, "score_calculator": total_calc})
