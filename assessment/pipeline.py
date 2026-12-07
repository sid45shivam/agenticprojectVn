"""Batch orchestration: discover -> analyse -> retrieve -> grade -> verify -> QC -> feedback -> report."""
from __future__ import annotations

import json
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

from .feedback import generate_feedback
from .graders import HeuristicGrader, detect_recommendation
from .models import AssignmentInfo, CriterionResult, Rubric, StudentEvaluation, Submission
from .q2 import grade_q2
from .quality import run_qc
from .reports import write_batch, write_student
from .rubric import parse_question_file, parse_rubric
from .submission import analyze_submission, load_submission, student_id_from_path

UNAVAILABLE = {"status": "UNAVAILABLE", "chunks": [],
               "message": "Context Limitation: no reference context available. Evaluated strictly against the approved rubric."}


def discover_submissions(directory: str | Path) -> List[Path]:
    d = Path(directory)
    return sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")) if d.is_dir() else []


class Evaluator:
    def __init__(self, rubric: Rubric, info: AssignmentInfo, grader, rag=None, top_k: int = 3,
                 min_similarity: Optional[float] = None, concepts_path: str = "Data/rubric_concepts.json"):
        self.rubric, self.info, self.grader, self.rag = rubric, info, grader, rag
        self.top_k, self.min_similarity = top_k, min_similarity
        p = Path(concepts_path)
        self.cfg: Dict[str, Any] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        self._ctx: Dict[str, Dict[str, Any]] = {}

    def context(self, q, c) -> Dict[str, Any]:
        """Per-criterion retrieval (student-independent, so cached across the batch)."""
        if c.cid not in self._ctx:
            if self.rag is None:
                self._ctx[c.cid] = UNAVAILABLE
            else:
                try:
                    self._ctx[c.cid] = self.rag.retrieve_for_rubric_evaluation(
                        f"Question {q.number}: {q.title}", f"{c.name}. {c.description}",
                        top_k=self.top_k, min_similarity=self.min_similarity)
                except Exception:
                    self._ctx[c.cid] = UNAVAILABLE
        return self._ctx[c.cid]

    @staticmethod
    def _unanswered(c) -> CriterionResult:
        return CriterionResult(cid=c.cid, qnum=c.qnum, name=c.name, max_marks=c.max_marks, score=0, band="no answer",
                               evidence=[], rationale="No answer was submitted for this question.", confidence="HIGH",
                               method="none", issues=["Question not answered."], missing=["answer"])

    def evaluate(self, sub: Submission) -> StudentEvaluation:
        ev = StudentEvaluation(student_id=sub.student_id, submission=sub, grader_name=getattr(self.grader, "name", "heuristic"))
        ev.analysis = analyze_submission(sub, self.rubric, self.info)

        for q in self.rubric.questions:
            ans = sub.answers.get(q.number, "")
            ctxs = {c.cid: self.context(q, c) for c in q.criteria}
            if not ans.strip():
                res = [self._unanswered(c) for c in q.criteria]
            elif q.number == self.info.eoq_question and self.info.eoq_params:
                res, ex, ver = grade_q2(q.criteria, ans, self.info.eoq_params)
                ev.verification, ev.q2_extraction = ver, ex.as_dict()
            else:
                res = [self.grader.grade(c, ans, ctxs[c.cid], q.prompt, q.title) for c in q.criteria]
                if q.number == self.info.case_question and self.cfg.get("recommendation"):
                    ev.recommended_option = detect_recommendation(ans, self.cfg)[0]
            for r in res:
                ctx = ctxs[r.cid]
                r.retrieved, r.context_status = list(ctx.get("chunks", [])), ctx.get("status", "UNAVAILABLE")
            ev.results.extend(res)

        ev.qc = run_qc(ev.results, self.rubric, sub, self.info, ev.verification, ev.recommended_option, ev.analysis)
        if ev.qc.status == "PASS" and not any(r.ungraded for r in ev.results):
            ev.feedback = generate_feedback(ev, self.rubric, self.info)
        return ev


def run_batch(data_dir: str = "Data", output_dir: str = ".", grader=None, rag=None, top_k: int = 3,
              min_similarity: Optional[float] = None, rag_note: str = "disabled",
              log=print) -> List[StudentEvaluation]:
    data = Path(data_dir)
    rubric = parse_rubric(data / "assignment_rubric.md")
    info = parse_question_file(data / "assignment_question.md", rubric)
    grader = grader or HeuristicGrader(data / "rubric_concepts.json")
    evaluator = Evaluator(rubric, info, grader, rag, top_k, min_similarity, str(data / "rubric_concepts.json"))

    files = discover_submissions(data / "submissions")
    log(f"[*] {len(files)} submission(s) discovered in {data / 'submissions'}")
    out, root, evals = [], Path(output_dir), []
    for f in files:
        try:
            ev = evaluator.evaluate(load_submission(f))
            write_student(root, ev, rubric, info)
            log(f"    {ev.student_id}: {ev.total}/{rubric.total}  QC={ev.qc.status}  confidence={ev.qc.confidence}  "
                f"escalate={'YES' if ev.qc.escalate else 'no'}")
        except Exception as exc:   # one bad submission must not stop the batch
            ev = StudentEvaluation(student_id=student_id_from_path(f), error=f"{type(exc).__name__}: {exc}")
            log(f"    {ev.student_id}: FAILED ({ev.error})")
            if log is print:
                traceback.print_exc()
        evals.append(ev)
    write_batch(root, evals, rubric, info, {"grader": getattr(grader, "name", "heuristic"), "rag": rag_note})
    return evals
