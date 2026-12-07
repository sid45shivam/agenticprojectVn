# Faculty Escalation Queue

- **Batch**: Distribution Network Design and Inventory Management (3 submissions evaluated)
- **Escalated Submissions**: 2 (`student_B`, `student_C`)
- **Non-Escalated Submissions**: 1 (`student_A` — ready for routine faculty sign-off at proposed 93/100)

---

## Escalation Item 1: `student_C` — Alternative Recommendation & Omitted Q2 Working

- **Submission**: `Data/submissions/student_submission_C.md`
- **Proposed Total**: `81 / 100` (`Q1: 16/25`, `Q2: 32/35`, `Q3: 33/40`)
- **Triggers**:
  1. **Out-of-List Case Recommendation & `LOW` Confidence (Q3 Criterion 6 — 7/7 proposed)**:
     - Instead of choosing Option A (Centralized) or Option B (Regional), Student C recommended a **hybrid network** retaining the central warehouse for inventory risk pooling while adding smaller regional facilities in high-demand, long-delivery locations.
     - Under `skills/rubric-evaluation/references/alternative_answer_guidelines.md` and `Data/assignment_question.md` ("There is no single mandatory recommendation. A well-justified alternative recommendation may receive full credit"), the argument is logically valid and supported by supply chain concepts (risk pooling, outbound transport reduction, two-tier complexity trade-off), as well as `supply_chain_strategy_reference.pdf (page 2)`.
     - **Faculty Decision Needed**: Confirm whether to accept the hybrid recommendation for `7/7` on Q3 Criterion 6 (proposed `33/40` for Q3).
  2. **Omitted Intermediate Working in Q2 (`MEDIUM` Confidence, Q2 Criteria 3–5)**:
     - `verify_eoq_chain` verified all four numerical values as `PASS` (`707`, `₹7,071`, `₹7,071`, `₹14,142`), **but** Student C omitted the formulas (`(D/Q)×S`, `(Q/2)×H`, addition) and substitutions for Ordering Cost, Holding Cost, and Total Relevant Cost.
     - **Faculty Decision Needed**: Confirm the 1-mark-per-criterion working deduction (`4/5, 4/5, 6/7` = `32/35`) vs. full `35/35` for exact answers.

---

## Escalation Item 2: `student_B` — Q2 Carry-Forward Partial Credit Policy (`LOW` Confidence)

- **Submission**: `Data/submissions/student_submission_B.md`
- **Proposed Total**: `45 / 100` (`Q1: 14/25`, `Q2: 22/35`, `Q3: 9/40`)
- **Trigger**:
  - **`LOW` Confidence on Q2 Criteria 3–5 (Carry-Forward Arithmetic)**:
    - Student B set up `EOQ = √(2 × 10,000 × 500 / 20) = √500,000` accurately, then miscalculated the square root as `EOQ ≈ 500 units` (true value: `707.11`, `FAIL` in `verify_eoq_chain`).
    - Student B then carried `Q = 500` into Annual Ordering Cost (`₹10,000`), Annual Holding Cost (`₹5,000`), and Total Relevant Cost (`₹15,000`). While all three values `FAIL` against true EOQ costs (`₹7,071.07`, `₹7,071.07`, `₹14,142.14`), `verify_eoq_chain` confirmed **`carry_forward_ok = true`** for all three — the formulas were applied accurately to the student's own `Q`.
    - Because `Data/assignment_rubric.md` states only the expected true-value outputs (`≈ ₹7,071`, `≈ ₹14,142`) and defines no carry-forward band, consequential partial credit of `3/5, 3/5, 4/7` (`10/17`) is proposed with `LOW` confidence.
  - **Faculty Decision Needed**: Confirm whether to award consequential carry-forward credit (`Q2 = 22/35`, total `45/100`) or apply strict true-value marking (`Q2 = 12/35`, total `35/100`).
