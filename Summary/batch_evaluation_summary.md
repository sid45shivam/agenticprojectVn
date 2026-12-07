# Batch Assignment Evaluation Summary

- **Assignment**: Distribution Network Design and Inventory Management (Supply Chain Management, 100 Marks)
- **Rubric Authority**: `Data/assignment_rubric.md`
- **RAG Index**: `chroma_db/` — 19 chunks ingested from `Data/reference_materials/` (`inventory_theory_handout.txt`, `lecture_notes_distribution_networks.md`, `supply_chain_strategy_reference.pdf`) using `sentence-transformers:all-MiniLM-L6-v2` (cosine similarity)
- **Submissions Evaluated**: 3 (`student_A`, `student_B`, `student_C`)
- **Governance Status**: **Proposed marks only — faculty retains final academic approval; no final marks released.**

## Batch Results Overview

| Student ID | Q1 (/25) | Q2 (/35) | Q3 (/40) | Proposed Total (/100) | Q2 Numerical Check | QC Status | Escalated |
|---|---:|---:|---:|---:|---|---|---|
| `student_A` | 24 | 35 | 34 | **93** | `PASS` | `PASS` | No |
| `student_B` | 14 | 22 | 9 | **45** | `FAIL` (`EOQ=500` vs `707.11`; `carry_forward_ok=true`) | `PASS (With Escalation)` | **Yes** |
| `student_C` | 16 | 32 | 33 | **81** | `PASS` (working omitted on costs) | `PASS (With Escalation)` | **Yes** |

## Criterion-Level Score Matrix

| Criterion | Max | `student_A` | `student_B` | `student_C` |
|---|---:|---:|---:|---:|
| Q1.1 Responsiveness Concept | 6 | 6 | 4 | 4 |
| Q1.2 Cost Trade-off | 6 | 5 | 3 | 3 |
| Q1.3 Warehouse Network Trade-off | 7 | 7 | 4 | 5 |
| Q1.4 Business Example | 6 | 6 | 3 | 4 |
| Q2.1 EOQ Formula & Inputs | 8 | 8 | 8 | 8 |
| Q2.2 EOQ Result | 10 | 10 | 4 | 10 |
| Q2.3 Annual Ordering Cost | 5 | 5 | 3* (`LOW`) | 4 (`MEDIUM`) |
| Q2.4 Annual Holding Cost | 5 | 5 | 3* (`LOW`) | 4 (`MEDIUM`) |
| Q2.5 Total Relevant Inventory Cost | 7 | 7 | 4* (`LOW`) | 6 (`MEDIUM`) |
| Q3.1 Transportation Cost | 7 | 5 | 0 | 5 |
| Q3.2 Inventory Cost | 7 | 6 | 2 | 7 |
| Q3.3 Responsiveness | 7 | 7 | 4 | 6 |
| Q3.4 Demand Variability | 6 | 4 (`MEDIUM`) | 0 | 4 (`MEDIUM`) |
| Q3.5 Scalability | 6 | 5 | 0 | 4 (`MEDIUM`) |
| Q3.6 Recommendation & Justification | 7 | 7 | 3 | 7 (`LOW`) |
| **Total** | **100** | **93** | **45** | **81** |

\* *Carry-forward partial credit applied to `student_B` Q2 C3–C5 pending faculty confirmation.*

## Deterministic Verification & Quality Control Checks

- **Verbatim Evidence Grounding**: 78 of 78 quoted excerpts across all evaluations (`31` for `student_A`, `22` for `student_B`, `25` for `student_C`) matched verbatim substrings in the original submission files.
- **Score Range Consistency (`consistency_checker.py`)**: `PASS` for all 3 submissions.
- **Total Score Verification (`score_calculator.py`)**: Confirmed `93`, `45`, and `81`.
- **RAG Context Limitations**: Top-3 retrieved chunks did not contain specific named business examples for Q1 Criterion 4 or explicit scalability guidance for Q3 Criterion 5; both were explicitly flagged as `Context Limitation` and evaluated strictly against `Data/assignment_rubric.md`.

## Faculty Action Required

Two submissions (`student_B` and `student_C`) are queued in `Summary/faculty_escalation_queue.md` for academic review prior to finalizing and releasing any marks.
