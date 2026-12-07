"""
Tests for the evaluation pipeline. They run fully offline: RAG uses the test-only hashing embedder
and the LLM grader is driven by a fake ``complete`` callable. Outputs go to temp directories.

    python -m unittest discover -s tests -v        (from the repo root)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ.setdefault("RAG_EMBEDDER", "hashing")

from assessment.graders import HeuristicGrader, LLMGrader
from assessment.models import CriterionResult
from assessment.pipeline import Evaluator, run_batch
from assessment.q2 import grade_q2
from assessment.quality import run_qc
from assessment.rubric import RubricError, parse_question_file, parse_rubric
from assessment.submission import load_submission
from assessment.text import quote_in_text
from rag_pipeline import RAGPipeline

RUBRIC = parse_rubric("Data/assignment_rubric.md")
INFO = parse_question_file("Data/assignment_question.md", RUBRIC)
SUBS = {p.stem[-1]: load_submission(p) for p in sorted(Path("Data/submissions").glob("student_submission_*.md"))}


def evaluator(grader=None, rag=None):
    return Evaluator(RUBRIC, INFO, grader or HeuristicGrader("Data/rubric_concepts.json"), rag)


def synth_submission(tmp: Path, name: str, q1: str, q2: str, q3: str) -> Path:
    p = tmp / f"student_submission_{name}.md"
    p.write_text(f"# S\n\n## Question 1\n\n{q1}\n\n## Question 2\n\n{q2}\n\n## Question 3\n\n{q3}\n", encoding="utf-8")
    return p


GOOD_Q2 = ("D = 10,000\n\nS = \u20b9500\n\nH = \u20b920\n\nEOQ = \u221a(2DS/H)\n\nEOQ = \u221a(2 \u00d7 10,000 \u00d7 500 / 20)\n\n"
           "EOQ \u2248 {eoq} units\n\nAnnual Ordering Cost = (10,000/{eoq}) \u00d7 500 = \u20b9{o}\n\n"
           "Annual Holding Cost = ({eoq}/2) \u00d7 20 = \u20b9{h}\n\nTotal Relevant Cost = \u20b9{o} + \u20b9{h} = \u20b9{t}\n")


class TestRubricParsing(unittest.TestCase):
    def test_structure_and_marks(self):
        self.assertEqual(RUBRIC.total, 100)
        self.assertEqual([(q.number, q.marks, len(q.criteria)) for q in RUBRIC.questions], [(1, 25, 4), (2, 35, 5), (3, 40, 6)])
        self.assertEqual([(b.lo, b.hi) for b in RUBRIC.question(2).criteria[0].bands], [(8, 8), (5, 7), (2, 4), (0, 1)])

    def test_inputs_parsed_from_question_file(self):
        self.assertEqual(INFO.eoq_params, {"D": 10000.0, "S": 500.0, "H": 20.0})
        self.assertEqual((INFO.eoq_question, INFO.case_question), (2, 3))
        self.assertEqual(set(INFO.options), {"A", "B"})

    def test_bad_rubric_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            txt = Path("Data/assignment_rubric.md").read_text(encoding="utf-8").replace("Responsiveness Concept \u2014 6 Marks", "Responsiveness Concept \u2014 9 Marks")
            (Path(t) / "r.md").write_text(txt, encoding="utf-8")
            with self.assertRaises(RubricError):
                parse_rubric(Path(t) / "r.md")


class TestQuestion2Deterministic(unittest.TestCase):
    def scores(self, sid):
        res, ex, ver = grade_q2(RUBRIC.question(2).criteria, SUBS[sid].answers[2], INFO.eoq_params)
        return [r.score for r in res], ver

    def test_scores_come_from_the_submission_text(self):
        self.assertEqual(self.scores("A")[0], [8, 10, 5, 5, 7])
        self.assertEqual(self.scores("B")[0], [8, 3, 3, 3, 4])
        self.assertEqual(self.scores("C")[0], [7, 10, 4, 4, 6])

    def test_verifier_status(self):
        self.assertEqual(self.scores("A")[1]["status"], "PASS")
        self.assertEqual(self.scores("B")[1]["status"], "FAIL")
        self.assertTrue(all(i["carry_forward_ok"] for i in self.scores("B")[1]["items"]))

    def test_changing_the_answer_changes_the_marks(self):
        good = GOOD_Q2.format(eoq=707, o="7,071", h="7,071", t="14,142")
        bad = GOOD_Q2.format(eoq=600, o="8,333", h="6,000", t="14,333")
        g, _, gv = grade_q2(RUBRIC.question(2).criteria, good, INFO.eoq_params)
        b, _, bv = grade_q2(RUBRIC.question(2).criteria, bad, INFO.eoq_params)
        self.assertEqual(sum(r.score for r in g), 35)
        self.assertEqual(gv["status"], "PASS")
        self.assertLess(sum(r.score for r in b), 35)
        self.assertEqual(bv["status"], "FAIL")

    def test_missing_values_are_reported_not_guessed(self):
        res, ex, ver = grade_q2(RUBRIC.question(2).criteria, "EOQ = \u221a(2DS/H)\n\nI am not sure.", INFO.eoq_params)
        self.assertEqual(ver["status"], "INCOMPLETE")
        self.assertEqual([r.score for r in res][2:], [0, 0, 0])


class TestEvidenceGrounding(unittest.TestCase):
    def test_every_quote_is_in_the_submission(self):
        ev = evaluator()
        for sid, sub in SUBS.items():
            out = ev.evaluate(sub)
            for r in out.results:
                for q in r.evidence:
                    self.assertTrue(quote_in_text(q, sub.text), f"{sid} {r.cid}: {q!r}")
            self.assertEqual(out.qc.status, "PASS", sid)

    def test_student_c_demand_variability_is_not_credited_for_text_never_written(self):
        out = evaluator().evaluate(SUBS["C"])
        r = next(r for r in out.results if r.cid == "Q3C4")
        self.assertLess(r.score, r.max_marks)
        self.assertIn("demand variability", r.missing)

    def test_quote_checker(self):
        t = "The regional network can reduce transportation distance.  It is faster."
        self.assertTrue(quote_in_text("can reduce transportation distance... It is faster", t))
        self.assertFalse(quote_in_text("facing high transportation costs", t))
        self.assertFalse(quote_in_text("...", t))


class TestNotHardcoded(unittest.TestCase):
    def test_new_student_is_discovered_and_graded_without_code_changes(self):
        with tempfile.TemporaryDirectory() as t:
            data = Path(t) / "Data"
            shutil.copytree("Data", data)
            synth_submission(data / "submissions", "D",
                             "Responsiveness is how quickly we serve customer demand.",
                             GOOD_Q2.format(eoq=707, o="7,071", h="7,071", t="14,142"),
                             "I recommend Option B because it cuts transportation distance and delivery time.")
            evals = run_batch(str(data), str(Path(t) / "out"), log=lambda *_: None)
            self.assertEqual(sorted(e.student_id for e in evals), ["Student A", "Student B", "Student C", "Student D"])
            d = next(e for e in evals if e.student_id == "Student D")
            self.assertEqual(d.question_total(2), 35)
            self.assertTrue((Path(t) / "out" / "quality_findings" / "quality_control_student_D.md").exists())

    def test_unanswered_question_scores_zero_and_is_flagged(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "student_submission_E.md"
            p.write_text("# S\n\n## Question 1\n\nResponsiveness means speed of delivery to customers.\n", encoding="utf-8")
            out = evaluator().evaluate(load_submission(p))
            self.assertEqual(out.question_total(2), 0)
            self.assertEqual(out.question_total(3), 0)
            self.assertEqual(out.analysis["missing"], [2, 3])

    def test_one_bad_submission_does_not_stop_the_batch(self):
        with tempfile.TemporaryDirectory() as t:
            data = Path(t) / "Data"
            shutil.copytree("Data", data)
            (data / "submissions" / "student_submission_Z.md").write_bytes(b"\xff\xfe\x00bad bytes")
            evals = run_batch(str(data), str(Path(t) / "out"), log=lambda *_: None)
            self.assertEqual(sum(1 for e in evals if e.error), 1)
            self.assertEqual(sum(1 for e in evals if not e.error), 3)
            self.assertIn("PROCESSING FAILED", (Path(t) / "out" / "Summary" / "faculty_escalation_queue.md").read_text(encoding="utf-8"))


class TestEscalationAndQC(unittest.TestCase):
    def test_hybrid_recommendation_is_escalated_others_are_not(self):
        ev = evaluator()
        self.assertTrue(ev.evaluate(SUBS["C"]).qc.escalate)
        self.assertFalse(ev.evaluate(SUBS["A"]).qc.escalate)
        self.assertFalse(ev.evaluate(SUBS["B"]).qc.escalate)

    def test_feedback_generated_only_when_qc_passes(self):
        out = evaluator().evaluate(SUBS["A"])
        self.assertIn("pending faculty approval", out.feedback)


def fake_llm(fabricate=False, bad_score=False, junk=False):
    def complete(system, prompt):
        if junk:
            return "I cannot help with that"
        quote = "This sentence was never written by the student." if fabricate else "Responsiveness means"
        score = 99 if bad_score else 1
        return json.dumps({"score": score, "band": "n/a", "evidence": [quote], "rationale": "ok", "confidence": "HIGH",
                           "issues": [], "supporting_context": [9]})
    return complete


class TestLLMGraderGuardrails(unittest.TestCase):
    def run_llm(self, **kw):
        sub = SUBS["B"]
        g = LLMGrader(fake_llm(**kw), retries=0)
        out = evaluator(g).evaluate(sub)
        return out

    def test_fabricated_quote_fails_qc_and_escalates(self):
        out = self.run_llm(fabricate=True)
        self.assertEqual(out.qc.status, "FAIL")
        self.assertTrue(out.qc.escalate)
        self.assertEqual(out.qc.confidence, "LOW")
        self.assertIsNone(out.feedback)
        self.assertIn("NOT found", next(c for c in out.qc.checks if c.item.startswith("2.")).notes)

    def test_out_of_range_score_is_caught_not_clamped(self):
        out = self.run_llm(bad_score=True)
        self.assertEqual(next(c for c in out.qc.checks if c.item.startswith("3.")).status, "FAIL")

    def test_invented_context_citation_is_flagged(self):
        out = self.run_llm()
        r = next(r for r in out.results if r.method == "llm")
        self.assertTrue(any("non-existent reference chunk" in i for i in r.issues))

    def test_garbage_model_output_is_ungraded_and_escalated(self):
        out = self.run_llm(junk=True)
        self.assertTrue(all(r.ungraded for r in out.results if r.method == "llm"))
        self.assertTrue(out.qc.escalate)

    def test_honest_llm_output_passes(self):
        out = self.run_llm()
        self.assertEqual(next(c for c in out.qc.checks if c.item.startswith("2.")).status, "PASS")

    def test_q2_is_never_delegated_to_the_llm(self):
        out = self.run_llm()
        self.assertTrue(all(r.method == "deterministic" for r in out.results if r.qnum == 2))


class TestRAG(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.rag = RAGPipeline(persist_directory=self.t.name, collection_name="wf_test", embedder="hashing")

    def tearDown(self):
        self.t.cleanup()

    def test_collection_is_cosine_and_scores_are_true_cosine(self):
        self.rag.ingest_directory("Data/reference_materials")
        self.assertEqual(self.rag.collection.metadata["hnsw:space"], "cosine")
        doc = self.rag.collection.get(limit=1)["documents"][0]
        top = self.rag.retrieve(doc, top_k=1)[0]
        self.assertAlmostEqual(top["similarity_score"], 1.0, places=3)
        for r in self.rag.retrieve("warehouse safety stock", top_k=5):
            self.assertTrue(0.0 <= r["similarity_score"] <= 1.0001)

    def test_reindex_really_clears_and_stale_chunks_are_pruned(self):
        with tempfile.TemporaryDirectory() as refs:
            (Path(refs) / "a.txt").write_text("1. Alpha\nAlpha content about widgets.\n\n2. Beta\nBeta content about gadgets.", encoding="utf-8")
            (Path(refs) / "b.txt").write_text("Gamma content about gizmos.", encoding="utf-8")
            self.rag.ingest_directory(refs)
            self.assertIn("b.txt", {m["source"] for m in self.rag.collection.get()["metadatas"]})
            (Path(refs) / "b.txt").unlink()
            s = self.rag.ingest_directory(refs)
            self.assertGreaterEqual(s["chunks_pruned"], 1)
            self.assertNotIn("b.txt", {m["source"] for m in self.rag.collection.get()["metadatas"]})
            self.rag.reset()
            self.assertEqual(self.rag.collection.count(), 0)

    def test_unpaginated_files_cite_sections_not_fake_pages(self):
        self.rag.ingest_directory("Data/reference_materials")
        cites = {c["citation"] for c in self.rag.retrieve("EOQ holding cost", top_k=6)}
        self.assertTrue(any("unpaginated; section:" in c for c in cites))
        self.assertFalse(any("(page 1)" in c and c.startswith("inventory") for c in cites))

    def test_pipeline_attaches_real_chunk_ids_and_qc_verifies_them(self):
        self.rag.ingest_directory("Data/reference_materials")
        out = evaluator(rag=self.rag).evaluate(SUBS["A"])
        ids = set(self.rag.collection.get(include=[])["ids"])
        for r in out.results:
            self.assertEqual(r.context_status, "AVAILABLE")
            self.assertTrue(all(c["id"] in ids for c in r.retrieved))
        self.assertEqual(next(c for c in out.qc.checks if c.item.startswith("6.")).status, "PASS")

    def test_without_rag_context_limitation_is_flagged_not_hidden(self):
        out = evaluator(rag=None).evaluate(SUBS["A"])
        self.assertEqual(next(c for c in out.qc.checks if c.item.startswith("6.")).status, "FLAG")
        self.assertTrue(all(r.context_status == "UNAVAILABLE" for r in out.results))

    def test_embedder_mismatch_is_loud(self):
        self.rag.ingest_directory("Data/reference_materials")
        from rag_pipeline import HashingEmbeddingFunction
        with self.assertRaises(RAGPipeline.CollectionMismatchError):
            RAGPipeline(persist_directory=self.t.name, collection_name="wf_test",
                        embedding_function=HashingEmbeddingFunction(), embedder_label="some-other-embedder")


if __name__ == "__main__":
    unittest.main(verbosity=2)
