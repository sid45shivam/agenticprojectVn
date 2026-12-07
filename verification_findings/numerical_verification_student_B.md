# Numerical Verification: student_B

- **Student Identifier**: `student_B`
- **Question**: Question 2 — EOQ Calculation (35 Marks)
- **Verification Script**: `skills/numerical-verification/scripts/numerical_verifier.py` (`verify_eoq_chain`)
- **Formula**: `EOQ = sqrt(2DS/H)`
- **Inputs (from `Data/assignment_question.md`)**: `D = 10,000 units`, `S = ₹500`, `H = ₹20`

## Verification Results

| Item | Student Result | Verified Result | Discrepancy | Status | Carry-Forward Consistent | Severity |
|---|---|---|---|---|---|---|
| EOQ (`Q`) | 500 units | 707.11 units | 207.11 units | FAIL | N/A | High |
| Annual Ordering Cost | ₹10,000 | ₹7,071.07 | +₹2,928.93 | FAIL | Yes (`true`) | Medium (consequential) |
| Annual Holding Cost | ₹5,000 | ₹7,071.07 | -₹2,071.07 | FAIL | Yes (`true`) | Medium (consequential) |
| Total Relevant Inventory Cost | ₹15,000 | ₹14,142.14 | +₹857.86 | FAIL | Yes (`true`) | Medium (consequential) |

- **Overall Verification Status**: `FAIL`
- **Severity**: `High` on EOQ result (`√500,000` was mis-evaluated as `500` instead of `~707.11`); `Medium (consequential)` on downstream costs where `carry_forward_ok = true`.

## Evaluation Impact

- **Criterion 1 (Formula & Inputs, 8 Marks)**: Student stated the correct formula `EOQ = √(2DS/H)` and substituted `D = 10,000`, `S = 500`, `H = 20` correctly to reach `√500,000`.
- **Criterion 2 (EOQ Result, 10 Marks)**: `verify_eoq` returned `FAIL` (`student_eoq = 500` vs `expected_eoq = 707.11`). Cannot receive top-band marks; eligible only for partial credit for correct approach prior to the square-root error.
- **Criteria 3–5 (Ordering Cost 5, Holding Cost 5, Total Relevant Cost 7)**: All three failed against true values (`₹10,000`, `₹5,000`, `₹15,000` vs `₹7,071.07`, `₹7,071.07`, `₹14,142.14`), **but** `carry_forward_ok = true` for all three — Student B applied the correct formulas `(10,000/500) × 500 = ₹10,000`, `(500/2) × 20 = ₹5,000`, and `₹10,000 + ₹5,000 = ₹15,000` consistently using their own `Q = 500`.
- Because `Data/assignment_rubric.md` does not explicitly define partial-credit bands for carry-forward errors in Criteria 3–5, carry-forward credit requires documented judgment and should be flagged (`MEDIUM` confidence / faculty review).
