"""Markdown writers for every stage's output, plus the batch summary and faculty escalation queue."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List

from .models import AssignmentInfo, Rubric, StudentEvaluation
from .submission import short_id

DIRS = {"analysis": "evaluation_findings", "evaluation": "evaluation_findings", "verification": "verification_findings",
        "qc": "quality_findings", "feedback": "feedback", "summary": "Summary"}

BANNER = {
    "heuristic": ("> **Grader: offline keyword/concept baseline.** Marks for Questions 1 and 3 are provisional proposals from "
                  "a heuristic that cannot judge depth or correctness. Question 2 is graded deterministically. "
                  "Faculty review is required before any mark is released."),
}


def _banner(grader: str) -> str:
    return BANNER.get(grader, f"> **Grader: {grader} (LLM).** Marks are proposals only; every quote was machine-checked "
                              "against the submission by quality control. Faculty approval is required before release.")


def _c(s) -> str:
    return re.sub(r"\s+", " ", str(s)).replace("|", "\\|").strip()


def fname(kind: str, ev: StudentEvaluation) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", short_id(ev.student_id)).strip("_") or "unknown"
    prefix = {"analysis": "submission_analysis", "evaluation": "rubric_evaluation", "verification": "numerical_verification",
              "qc": "quality_control", "feedback": "feedback", "summary": "summary"}[kind]
    return f"{prefix}_student_{slug}.md"


def _write(root: Path, kind: str, ev: StudentEvaluation, text: str) -> Path:
    d = root / DIRS[kind]
    d.mkdir(parents=True, exist_ok=True)
    p = d / fname(kind, ev)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def analysis_md(ev: StudentEvaluation, info: AssignmentInfo) -> str:
    a = ev.analysis or {}
    L = [f"# Submission Analysis: {ev.student_id}", "",
         f"- **Assignment**: {info.title} ({info.subject})",
         f"- **Questions detected**: {a.get('detected')}  |  **Missing**: {a.get('missing') or 'none'}",
         f"- **Numerical verification required**: {'Yes' if a.get('needs_numerical_verification') else 'No'}", "",
         "| Q | Title | Status | Answer type | Words | Numerical check | Flags |", "|---|---|---|---|---|---|---|"]
    for q in a.get("questions", []):
        L.append(f"| {q['number']} | {_c(q['title'])} | {q['status']} | {q['answer_type']} | {q['words']} | "
                 f"{'Yes' if q['numerical_verification_required'] else 'No'} | {_c('; '.join(q['flags']) or '-')} |")
    if a.get("unexpected_questions"):
        L += ["", f"**Unexpected question numbers (ignored)**: {a['unexpected_questions']}"]
    return "\n".join(L) + "\n"


def evaluation_md(ev: StudentEvaluation, rubric: Rubric) -> str:
    L = [f"# Rubric Evaluation: {ev.student_id}", "", _banner(ev.grader_name), "",
         f"**Proposed total: {ev.total}/{rubric.total}** (pending faculty approval)", ""]
    for q in rubric.questions:
        rs = [r for r in ev.results if r.qnum == q.number]
        L += [f"## Question {q.number}: {q.title} \u2014 {sum(r.score for r in rs)}/{q.marks}", "",
              "| Criterion | Max | Proposed | Rubric band | Student evidence (verbatim) | Rationale | Confidence | Method |",
              "|---|---|---|---|---|---|---|---|"]
        for r in rs:
            ev_txt = " / ".join(f"\u201c{_c(e)}\u201d" for e in r.evidence) or "_none_"
            L.append(f"| {r.cid} {_c(r.name)} | {r.max_marks} | **{r.score}** | {_c(r.band)} | {ev_txt} | {_c(r.rationale)} | "
                     f"{r.confidence} | {r.method} |")
        L.append("")
    L += ["## Retrieved reference context (supporting evidence only)", "",
          "_The rubric is the scoring authority. Chunks below were retrieved for each criterion; they do not drive the marks "
          "unless the LLM grader lists them under 'cited'._", ""]
    for r in ev.results:
        if r.context_status != "AVAILABLE":
            L.append(f"- **{r.cid}**: Context Limitation \u2014 no reference context available; evaluated strictly against the rubric.")
            continue
        L.append(f"- **{r.cid}** {_c(r.name)}" + (f" \u2014 cited by grader: {', '.join(r.cited_ids)}" if r.cited_ids else ""))
        for ch in r.retrieved:
            sim = ch.get("similarity_score")
            L.append(f"  - `{ch['id']}` \u00b7 {ch.get('citation', ch['source'])} \u00b7 cosine {sim if sim is not None else 'n/a'}")
    return "\n".join(L) + "\n"


def verification_md(ev: StudentEvaluation) -> str:
    v = ev.verification
    L = [f"# Numerical Verification Report: {ev.student_id}", "",
         "**Script**: `skills/numerical-verification/scripts/numerical_verifier.py` (deterministic; no LLM)", ""]
    if v is None:
        return "\n".join(L + ["Not applicable: no verifiable calculation found for this submission."]) + "\n"
    x = ev.q2_extraction or {}
    L += [f"**Inputs (parsed from the question file)**: D={v['inputs']['D']:g}, S={v['inputs']['S']:g}, H={v['inputs']['H']:g}",
          f"**Overall status**: **{v['status']}**", "",
          "## Numbers extracted from the student's answer", "",
          f"- Formula \u221a(2DS/H) written out: {'yes' if x.get('formula_stated') else 'no'}",
          f"- Substitution evaluates to the correct radicand: {x.get('substitution_correct')}",
          f"- EOQ stated: {x.get('eoq')}", "",
          "## Verification", "",
          "| Calculation | Student | Verified (true EOQ) | Difference | Status | Consistent with student's own Q? |",
          "|---|---|---|---|---|---|"]
    e = v["eoq"]
    L.append(f"| EOQ | {e['student_eoq']} | {e['expected_eoq']} | {e['difference']} | **{e['status']}** | n/a |")
    for it in v["items"]:
        cf = "yes" if it.get("carry_forward_ok") else "no"
        L.append(f"| {it['item']} | {it['student']} | {it['expected']} | {it['difference']} | **{it['status']}** | {cf} |")
    L += ["", "## Raw script output", "", "```json", json.dumps(v, indent=2, ensure_ascii=False), "```"]
    return "\n".join(L) + "\n"


def qc_md(ev: StudentEvaluation) -> str:
    q = ev.qc
    L = [f"# Quality Control Report: {ev.student_id}", "", f"**QC status**: **{q.status}**  |  **Confidence**: **{q.confidence}**  |  "
         f"**Faculty escalation**: **{'REQUIRED' if q.escalate else 'not required'}**", "",
         "| Check | Result | Notes |", "|---|---|---|"]
    L += [f"| {c.item} | **{c.status}** | {_c(c.notes)} |" for c in q.checks]
    if q.reasons:
        L += ["", "## Escalation reasons", ""] + [f"- {r}" for r in q.reasons]
    L += ["", "## Script outputs", "", "```json", json.dumps(q.script_outputs, indent=2, ensure_ascii=False), "```"]
    return "\n".join(L) + "\n"


def feedback_md(ev: StudentEvaluation) -> str:
    if ev.feedback:
        return ev.feedback
    return (f"# Student Feedback Report: {ev.student_id}\n\n**Withheld.** Feedback is only generated after quality control passes "
            "and every criterion is graded. See `quality_findings/` for the reason; faculty will review this submission.\n")


def summary_md(ev: StudentEvaluation, rubric: Rubric, info: AssignmentInfo) -> str:
    q = ev.qc
    L = [f"# Consolidated Evaluation Summary: {ev.student_id}", "", _banner(ev.grader_name), "",
         f"**Assignment**: {info.title}  ", f"**Proposed total**: **{ev.total}/{rubric.total}** \u2014 pending faculty approval", "",
         "| Question | Max | Proposed | % |", "|---|---|---|---|"]
    for qu in rubric.questions:
        t = ev.question_total(qu.number)
        L.append(f"| Q{qu.number} {_c(qu.title)} | {qu.marks} | {t} | {100 * t / qu.marks:.0f}% |")
    L += ["", f"- Numerical verification: **{ev.verification['status'] if ev.verification else 'N/A'}**",
          f"- QC: **{q.status}**, confidence **{q.confidence}**",
          f"- Faculty escalation: **{'REQUIRED' if q.escalate else 'not required'}**"]
    for r in q.reasons:
        L.append(f"  - {r}")
    L += ["", "Detail: " + ", ".join(f"`{DIRS[k]}/{fname(k, ev)}`" for k in ("evaluation", "verification", "qc", "feedback"))]
    return "\n".join(L) + "\n"


def write_student(root: Path, ev: StudentEvaluation, rubric: Rubric, info: AssignmentInfo) -> List[Path]:
    return [
        _write(root, "analysis", ev, analysis_md(ev, info)),
        _write(root, "evaluation", ev, evaluation_md(ev, rubric)),
        _write(root, "verification", ev, verification_md(ev)),
        _write(root, "qc", ev, qc_md(ev)),
        _write(root, "feedback", ev, feedback_md(ev)),
        _write(root, "summary", ev, summary_md(ev, rubric, info)),
    ]


def write_batch(root: Path, evals: List[StudentEvaluation], rubric: Rubric, info: AssignmentInfo, meta: dict) -> List[Path]:
    d = root / DIRS["summary"]
    d.mkdir(parents=True, exist_ok=True)
    ok = [e for e in evals if not e.error]
    bad = [e for e in evals if e.error]
    L = ["# Batch Evaluation Summary", "", f"**Assignment**: {info.title} ({info.subject})  ",
         f"**Submissions processed**: {len(evals)} ({len(ok)} evaluated, {len(bad)} failed)  ",
         f"**Grader**: {meta.get('grader')}  |  **Reference retrieval**: {meta.get('rag')}", "",
         _banner(meta.get("grader", "heuristic")), "",
         "| Student | " + " | ".join(f"Q{q.number}/{q.marks}" for q in rubric.questions) + f" | Total/{rubric.total} | Numerical | QC | Confidence | Escalate |",
         "|---|" + "---|" * (len(rubric.questions) + 5)]
    for e in ok:
        qs = " | ".join(str(e.question_total(q.number)) for q in rubric.questions)
        L.append(f"| {e.student_id} | {qs} | **{e.total}** | {e.verification['status'] if e.verification else 'N/A'} | "
                 f"{e.qc.status} | {e.qc.confidence} | {'YES' if e.qc.escalate else 'no'} |")
    if bad:
        L += ["", "## Failed submissions (processing continued for the rest)", ""] + [f"- **{e.student_id}**: {e.error}" for e in bad]
    L += ["", "All marks are proposals; faculty retains final academic approval."]
    p1 = d / "batch_evaluation_summary.md"
    p1.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")

    Q = ["# Faculty Escalation Queue", ""]
    esc = [e for e in ok if e.qc.escalate] + bad
    if not esc:
        Q.append("No submissions require escalation.")
    for e in esc:
        Q.append(f"## {e.student_id}" + (f" \u2014 proposed {e.total}/{rubric.total}" if not e.error else " \u2014 PROCESSING FAILED"))
        for r in ([f"Processing error: {e.error}"] if e.error else e.qc.reasons):
            Q.append(f"- {r}")
        Q.append("")
    p2 = d / "faculty_escalation_queue.md"
    p2.write_text("\n".join(Q) + "\n", encoding="utf-8", newline="\n")
    return [p1, p2]
