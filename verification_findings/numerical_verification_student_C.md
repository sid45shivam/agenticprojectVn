# Numerical Verification: student_C

- **Student Identifier**: `student_C`
- **Question**: Question 2 — EOQ Calculation (35 Marks)
- **Verification Script**: `skills/numerical-verification/scripts/numerical_verifier.py` (`verify_eoq_chain`)
- **Formula**: `EOQ = sqrt(2DS/H)`
- **Inputs (from `Data/assignment_question.md`)**: `D = 10,000 units`, `S = ₹500`, `H = ₹20`

## Verification Results

| Item | Student Result | Verified Result | Discrepancy | Status | Carry-Forward Consistent | Severity |
|---|---|---|---|---|---|---|
| EOQ (`Q`) | 707 units | 707.11 units | 0.11 units | PASS | N/A | None |
| Annual Ordering Cost | ₹7,071 | ₹7,071.07 | -₹0.07 | PASS | Yes (`true`) | None |
| Annual Holding Cost | ₹7,071 | ₹7,071.07 | -₹0.07 | PASS | Yes (`true`) | None |
| Total Relevant Inventory Cost | ₹14,142 | ₹14,142.14 | -₹0.14 | PASS | Yes (`true`) | None |

- **Overall Verification Status**: `PASS`
- **Severity**: `None` on numerical accuracy (minor standard rounding). **Structural Note**: Intermediate formulas and working steps were omitted for Annual Ordering Cost, Annual Holding Cost, and Total Relevant Cost.

## Evaluation Impact

- All four numerical values match the verified EOQ chain within tolerance (`PASS`).
- For **Criterion 1 & 2**, Student C showed `EOQ = √(2 × 10,000 × 500 / 20)`, `EOQ = √500,000`, and `EOQ ≈ 707 units` (note: the symbolic formula `EOQ = √(2DS/H)` was not written separately before substitution).
- For **Criteria 3–5**, the final numerical values (`₹7,071`, `₹7,071`, `₹14,142`) are exact/correct (`PASS`), **but** no formulas or calculation steps are shown, whereas assignment instructions state: `"Show calculations clearly for numerical questions."` This deduction/judgment is evaluated in `rubric-evaluation` and flagged for transparency.
