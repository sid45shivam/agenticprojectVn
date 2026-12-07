# Assignment Evaluation: Rubric Grading + Deterministic Verification + Local RAG

A batch pipeline that proposes marks for student submissions against an approved rubric, verifies
numerical work with deterministic code, retrieves supporting course material from a local vector
database, machine-checks its own output, and escalates anything doubtful to faculty.
**It only proposes marks; faculty approve them.**

> **Status, stated plainly**
> * Question 2 (EOQ) is graded **deterministically** from the numbers in each submission.
> * Questions 1 and 3 are graded by a pluggable grader: an **offline keyword/concept baseline**
>   (default, no API needed, provisional) or an **LLM grader** (`--grader llm`, needs your API key).
>   The LLM path is implemented and unit-tested against a mocked model; it has **not** been run
>   against a live model by the author of this change.
> * Nothing is hardcoded: marks come from `Data/assignment_rubric.md` and the files in `Data/submissions/`.

## 1. What each stage really does

| Stage | Implementation | Decides marks? |
|---|---|---|
| Ingest references | `rag_pipeline.py`: PDF/TXT/MD → section-aware overlapping chunks → local MiniLM embeddings → persistent ChromaDB (cosine) | no |
| Parse rubric & question | `assessment/rubric.py`: bands, maxima, EOQ inputs (D, S, H) and case options are read from the files; the parser refuses a rubric whose marks do not add up | defines the scale |
| Skill 1 - submission analysis | `assessment/submission.py`: splits answers by question, classifies type, flags missing/brief answers | no |
| Retrieval | one query **per criterion** (top-k, default 3), cached across the batch; chunk ids, files, pages/sections and cosine scores are recorded | no (supporting evidence only) |
| Skill 2 - rubric evaluation | Q2: `assessment/q2.py` (deterministic). Q1/Q3: `HeuristicGrader` or `LLMGrader` | yes (proposal) |
| Skill 3 - numerical verification | `skills/numerical-verification/scripts/numerical_verifier.py`: EOQ, ordering, holding and total cost vs. true values **and** vs. the student's own Q (carry-forward detection) | feeds Q2 marks |
| Skill 4 - quality control | `assessment/quality.py`: 10 checks incl. quote grounding, rubric bands, total, numerics alignment, citation integrity | can veto / escalate |
| Skill 5 - feedback | `assessment/feedback.py`: built only from the validated evaluation; withheld if QC fails or a criterion is ungraded | no |
| Reports | per-student analysis, evaluation, verification, QC, feedback, summary + batch summary + `faculty_escalation_queue.md` | - |

## 2. Guardrails (what QC actually enforces)

* **Evidence grounding** - every quoted excerpt must be a verbatim fragment of the submission (whitespace/case-insensitive, `...` allowed for skips). A fabricated quote fails QC, withholds feedback and escalates.
* **Scores** - within `0..max` and inside a defined rubric band; out-of-range LLM scores are *reported*, never silently clamped.
* **Numerics** - a failed EOQ cannot sit in the top band; a missing value cannot earn marks.
* **Citations** - anything a grader claims to rely on must be a chunk that was actually retrieved for that criterion. If no context is available the report says `Context Limitation` and the student is not penalised.
* **Alternative answers** - a recommendation outside the listed options (e.g. a hybrid network) is not penalised for that alone, but is escalated for academic judgement.
* **Failure isolation** - one broken submission is logged in the escalation queue; the rest of the batch continues.
* The LLM prompt treats the student's answer as untrusted data and instructs the model to ignore instructions inside it.

## 3. Graders

* **`heuristic` (default)** - matches rubric aspects (regexes in `Data/rubric_concepts.json`) per sentence, then maps coverage to the rubric's bands. Its evidence is always a real sentence from the answer. It cannot judge depth, correctness or reasoning, so every Q1/Q3 mark it gives is a *provisional baseline*. Where the rubric defines no bands (Q3 criteria 1-5) a documented proportional scale is used.
* **`llm`** - `python workflow_orchestrator.py --grader llm --provider anthropic` (or `openai --model ...`). Reads `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` from the environment; install the SDK you use (`pip install anthropic` or `openai`). Model defaults can be overridden with `--model` or `ASSESS_LLM_MODEL`. The model must return a strict JSON object (score, band, verbatim evidence, rationale, confidence, supporting chunk numbers); invalid output is retried once, then the criterion is marked *ungraded* and escalated. Q2 is never delegated to the LLM.

Carry-forward policy for Q2 (the rubric has no band for it): a correct method applied to the student's own wrong EOQ earns 60% of the criterion; a correct value without shown working loses 1 mark. Both are flagged `MEDIUM` confidence in the reports so faculty can override them.

## 4. RAG details

* Collection uses **cosine** distance, so `similarity_score` is a true cosine similarity.
* The collection records the embedder that built it. Opening it with a different embedder or distance raises `CollectionMismatchError` instead of mixing incompatible vectors; fix with `--reindex`.
* `--reindex` deletes and recreates the collection; ordinary ingestion prunes chunks of deleted/shrunken files so stale text can never be cited.
* `.md`/`.txt` files have no pages: citations read `file (unpaginated; section: ...)`; PDFs cite real page numbers.
* Embedding backend: Sentence-Transformers, falling back (with a stderr warning) to the ONNX build of the same model. `--embedder hashing` is a **test-only** offline embedder.

## 5. Setup and usage (Python 3.10+)

```powershell
python -m venv venv ; .\venv\Scripts\Activate.ps1
pip install -r requirements.txt

python rag_pipeline.py ingest --reindex                    # build the vector index
python rag_pipeline.py query "centralized vs regional warehouse risk pooling" --top-k 3
python workflow_orchestrator.py                            # batch run, heuristic grader
python workflow_orchestrator.py --grader llm --provider anthropic
python workflow_orchestrator.py --output-dir runs/fall-2026   # keep real runs out of the sample folders
```

Dropping a new `student_submission_X.md` into `Data/submissions/` is all that is needed to evaluate another student.

### Tests (offline, ~1 s)

```powershell
python -m unittest discover -s tests -v     # pipeline, guardrails, LLM mock, RAG behaviour
python test_rag.py                          # original RAG suite (needs the real embedder to download once)
```
Set `RAG_EMBEDDER=hashing` to run either suite on a machine that cannot download the MiniLM model. Semantic retrieval quality should be checked once with the real model.

## 6. Sample results (the 3 sample submissions, heuristic grader, no retrieval)

| Student | Q1/25 | Q2/35 | Q3/40 | Total | Numerical | Escalated |
|---|---|---|---|---|---|---|
| A | 25 | 35 | 37 | 97 | PASS | no |
| B | 13 | 21 | 14 | 48 | FAIL (EOQ 500 vs 707.11; carry-forward credit) | no |
| C | 16 | 31 | 31 | 78 | PASS | **yes** (hybrid recommendation) |

Q2 totals are exact and reproducible. Q1/Q3 are baseline proposals and should be reviewed. Earlier versions of this repo
reported 96 / 44 / 86 from a hardcoded table whose "evidence" for Student C's Q3 did not appear in the submission; those numbers
should not be relied on.

## 7. Limitations

* The heuristic baseline is keyword-based and generous on short, on-topic text; the LLM grader is the intended path for real marking.
* Q2 extraction targets the line/label style used in the sample answers (`EOQ ≈ N units`, "Annual Ordering Cost ...", `₹` amounts). Unusual layouts may yield `MISSING` values, which are reported and never guessed.
* `Data/rubric_concepts.json` is tied to this assignment; a new assignment needs its own concept file (or the LLM grader).
* Reference context supports the grader's reasoning but does not change heuristic marks.

## 8. Project structure

```text
workflow_orchestrator.py        CLI
assessment/                     rubric.py submission.py q2.py graders.py quality.py feedback.py reports.py pipeline.py models.py text.py
rag_pipeline.py                 ingestion + retrieval
skills/                         skill specifications; numerical-verification/scripts hold the deterministic checks
Data/                           question, rubric, rubric_concepts.json, submissions/, reference_materials/
tests/test_workflow.py          pipeline tests;   test_rag.py  RAG tests
evaluation_findings/ verification_findings/ quality_findings/ feedback/ Summary/    generated reports
```
