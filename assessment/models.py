"""Plain data containers shared by all pipeline stages."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

CONFIDENCE_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


@dataclass
class Band:
    lo: int
    hi: int
    description: str


@dataclass
class Criterion:
    qnum: int
    num: int
    name: str
    max_marks: int
    description: str = ""
    bands: List[Band] = field(default_factory=list)

    @property
    def cid(self) -> str:
        return f"Q{self.qnum}C{self.num}"

    @property
    def has_bands(self) -> bool:
        return bool(self.bands)


@dataclass
class Question:
    number: int
    title: str
    marks: int
    criteria: List[Criterion]
    prompt: str = ""


@dataclass
class Rubric:
    total: int
    questions: List[Question]
    policy: List[str] = field(default_factory=list)

    def criteria(self) -> List[Criterion]:
        return [c for q in self.questions for c in q.criteria]

    def question(self, number: int) -> Optional[Question]:
        return next((q for q in self.questions if q.number == number), None)


@dataclass
class AssignmentInfo:
    title: str
    subject: str
    eoq_question: Optional[int]
    eoq_params: Optional[Dict[str, float]]          # {"D":..,"S":..,"H":..}
    options: Dict[str, str]                         # e.g. {"A": "Centralized Network", ...}
    case_question: Optional[int]


@dataclass
class Submission:
    student_id: str            # "Student A"
    path: str
    raw: str
    text: str                  # normalised markdown
    answers: Dict[int, str]    # question number -> normalised answer text


@dataclass
class CriterionResult:
    cid: str
    qnum: int
    name: str
    max_marks: int
    score: int
    band: str
    evidence: List[str]                    # verbatim fragments of the student's answer
    rationale: str
    confidence: str                        # HIGH | MEDIUM | LOW
    method: str                            # deterministic | heuristic | llm | none
    issues: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)       # rubric aspects not found
    retrieved: List[Dict[str, Any]] = field(default_factory=list)   # RAG chunks given as context
    cited_ids: List[str] = field(default_factory=list)     # chunk ids the grader says it relied on
    context_status: str = "UNAVAILABLE"
    ungraded: bool = False


@dataclass
class QCCheck:
    item: str
    status: str     # PASS | FAIL | FLAG
    notes: str


@dataclass
class QCReport:
    checks: List[QCCheck]
    status: str                 # PASS | FAIL
    confidence: str
    escalate: bool
    reasons: List[str]
    script_outputs: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StudentEvaluation:
    student_id: str
    submission: Optional[Submission] = None
    analysis: Optional[Dict[str, Any]] = None
    results: List[CriterionResult] = field(default_factory=list)
    verification: Optional[Dict[str, Any]] = None
    q2_extraction: Optional[Dict[str, Any]] = None
    recommended_option: Optional[str] = None
    qc: Optional[QCReport] = None
    feedback: Optional[str] = None
    grader_name: str = "heuristic"
    error: Optional[str] = None

    def question_total(self, qnum: int) -> int:
        return sum(r.score for r in self.results if r.qnum == qnum)

    @property
    def total(self) -> int:
        return sum(r.score for r in self.results)
