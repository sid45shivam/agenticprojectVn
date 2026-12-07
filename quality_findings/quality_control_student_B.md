# Quality Control Report: student_B

- **Student Identifier**: `student_B`
- **QC Status**: `PASS (With Escalation)`
- **Overall Confidence**: `MEDIUM` (12 criteria `HIGH`, 3 criteria `LOW`)
- **Escalation Required**: `Yes`
- **Escalation Reason**: `LOW` confidence on Q2 Criteria 3–5 because `verify_eoq_chain` failed against true values (`EOQ = 500` vs `707.11`) while passing `carry_forward_ok = true`, and `Data/assignment_rubric.md` has no explicit carry-forward partial-credit band (requires faculty confirmation of the `10/17` consequential marks vs. `0/17`).

## 10-Point QC Verification

1. **Rubric Alignment**: PASS — Q1, Q2 C1–C2, and Q3 align directly with `Data/assignment_rubric.md`. Q2 C3–C5 rely on consequential carry-forward judgment where the rubric specifies only true-value targets.
2. **Evidence Supporting Each Score**: PASS — 22 of 22 quoted evidence excerpts verified verbatim in `Data/submissions/student_submission_B.md`; omitted Q3 criteria (C1, C4, C5) accurately recorded as absent (`0` marks).
3. **Score Limits (`consistency_checker.py`)**: PASS — `{"status": "PASS", "issues": []}` across all 15 criteria.
4. **Total Score Calculation (`score_calculator.py`)**: PASS — `Q1 (14) + Q2 (22) + Q3 (9) = 45 / 100`.
5. **Numerical Verification Alignment (`verify_eoq_chain`)**: PASS — Failed EOQ (`500` vs `707.11`) is kept out of the top band (`4/10` on Q2 C2). Downstream costs (`₹10,000`, `₹5,000`, `₹15,000`) reflect `status = FAIL` vs. true values and `carry_forward_ok = true`, aligned with `3/5`, `3/5`, `4/7` consequential credit.
6. **Unsupported Assumptions**: PASS — Carry-forward partial credit assumption is explicitly disclosed and flagged `LOW` confidence rather than hidden; `Context Limitation` flagged on Q1 C4 and Q3 C5.
7. **Conflicting Evidence / Citation Integrity**: PASS — All citations match retrieved RAG chunks from `rag_pipeline.py query`.
8. **Alternative Valid Approaches**: N/A — Student B selected Option B.
9. **Ambiguity**: Present in Q2 C3–C5 regarding institutional policy for carry-forward marks when `Data/assignment_rubric.md` is silent.
10. **Confidence & Escalation**: Escalate Q2 Criteria 3–5 (`LOW` confidence) to faculty for final academic decision on carry-forward partial credit. Feedback may be drafted provisionally pending faculty approval.
