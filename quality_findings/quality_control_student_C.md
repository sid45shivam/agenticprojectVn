# Quality Control Report: student_C

- **Student Identifier**: `student_C`
- **QC Status**: `PASS (With Escalation)`
- **Overall Confidence**: `MEDIUM` (10 criteria `HIGH`, 4 criteria `MEDIUM`, 1 criterion `LOW`)
- **Escalation Required**: `Yes`
- **Escalation Reason**: (1) Q3 Criterion 6 recommends an alternative **hybrid network** outside the listed Option A / Option B choices (`LOW` confidence, requires faculty academic judgment); (2) Q2 Criteria 3–5 apply a 1-mark working-omission deduction where final numerical values are exact (`MEDIUM` confidence).

## 10-Point QC Verification

1. **Rubric Alignment**: PASS — Q1, Q2, and Q3 criteria follow `Data/assignment_rubric.md` and `skills/rubric-evaluation/references/alternative_answer_guidelines.md`.
2. **Evidence Supporting Each Score**: PASS — 25 of 25 quoted evidence excerpts verified verbatim in `Data/submissions/student_submission_C.md`.
3. **Score Limits (`consistency_checker.py`)**: PASS — `{"status": "PASS", "issues": []}` across all 15 criteria.
4. **Total Score Calculation (`score_calculator.py`)**: PASS — `Q1 (16) + Q2 (32) + Q3 (33) = 81 / 100`.
5. **Numerical Verification Alignment (`verify_eoq_chain`)**: PASS — All 4 numerical values verified `PASS`; working-omission deductions (`4/5, 4/5, 6/7`) on Q2 C3–C5 are transparently documented and aligned with assignment instructions ("Show calculations clearly for numerical questions").
6. **Unsupported Assumptions**: PASS — `Context Limitation` explicitly noted on Q1 C4 and Q3 C5; deductions on Q2 C3–C5 are flagged `MEDIUM` confidence.
7. **Conflicting Evidence / Citation Integrity**: PASS — All citations correspond strictly to retrieved RAG chunks; `supply_chain_strategy_reference.pdf (page 2)` supports the academic validity of hybrid recommendations when backed by trade-off analysis.
8. **Alternative Valid Approaches**: PASS — Student C's Q3 hybrid recommendation satisfies all four checks in `alternative_answer_guidelines.md` and is not penalized for departing from Option A / Option B.
9. **Ambiguity**: Academic judgment required on whether Q3's hybrid recommendation merits full `7/7` credit on Criterion 6 and whether Q2 C3–C5 omitted intermediate steps should incur the 1-mark-per-criterion deduction (`32/35` vs `35/35`).
10. **Confidence & Escalation**: Escalate to faculty review queue for Q3 hybrid recommendation (`LOW` confidence / outside listed options) and note Q2 working deductions (`MEDIUM` confidence). Provisional feedback drafted aligned with proposed evaluation.
