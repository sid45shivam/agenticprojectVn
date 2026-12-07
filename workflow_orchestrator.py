"""
Batch assignment evaluation CLI.

Examples
--------
    python workflow_orchestrator.py                          # offline heuristic grader + RAG context
    python workflow_orchestrator.py --grader llm --provider anthropic
    python workflow_orchestrator.py --output-dir runs/2026-fall --no-rag

Every mark comes from the submission text and the rubric file: nothing is hardcoded. See README.
"""
from __future__ import annotations

import argparse
import sys

from assessment.graders import HeuristicGrader, LLMGrader, make_complete_fn
from assessment.pipeline import run_batch


def build_rag(args):
    if args.no_rag:
        return None, "disabled (--no-rag): Context Limitation flagged on every criterion"
    try:
        from rag_pipeline import RAGPipeline
        rag = RAGPipeline(persist_directory=args.db_dir, embedder=args.embedder)
        if args.reindex:
            rag.reset()
        if rag.collection.count() == 0 or args.reindex:
            s = rag.ingest_directory(f"{args.data_dir}/reference_materials")
            print(f"[*] Indexed {s.get('chunks_ingested', 0)} chunks ({s.get('status')})")
        else:
            rag.ingest_directory(f"{args.data_dir}/reference_materials")   # idempotent refresh + prune
        return rag, f"{rag.embedder_label}, cosine, top-{args.top_k} per criterion"
    except Exception as exc:   # never silently pretend retrieval worked
        print(f"[!] Reference retrieval unavailable: {type(exc).__name__}: {exc}", file=sys.stderr)
        print("[!] Continuing with Context Limitation flagged on every criterion.", file=sys.stderr)
        return None, f"UNAVAILABLE ({type(exc).__name__}); Context Limitation flagged"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Batch assignment evaluation (proposals only; faculty approves)")
    ap.add_argument("--data-dir", default="Data")
    ap.add_argument("--output-dir", default=".", help="root for evaluation_findings/, verification_findings/, ... (default: repo root)")
    ap.add_argument("--db-dir", default="chroma_db")
    ap.add_argument("--grader", choices=["heuristic", "llm"], default="heuristic")
    ap.add_argument("--provider", choices=["anthropic", "openai"], default="anthropic")
    ap.add_argument("--model", default=None)
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--top-k", type=int, default=3)
    ap.add_argument("--min-similarity", type=float, default=None)
    ap.add_argument("--embedder", choices=["auto", "sentence-transformers", "onnx", "hashing"], default=None)
    ap.add_argument("--reindex", action="store_true", help="rebuild the vector index from scratch")
    ap.add_argument("--no-rag", action="store_true")
    args = ap.parse_args(argv)

    rag, note = build_rag(args)
    if args.grader == "llm":
        grader = LLMGrader(make_complete_fn(args.provider, args.model, args.temperature), label=f"llm:{args.provider}")
    else:
        grader = HeuristicGrader(f"{args.data_dir}/rubric_concepts.json")
    evals = run_batch(args.data_dir, args.output_dir, grader, rag, args.top_k, args.min_similarity, note)
    n_esc = sum(1 for e in evals if e.error or e.qc.escalate)
    print(f"[+] Done: {len(evals)} processed, {n_esc} need faculty review. Reports in {args.output_dir}/")
    return 0 if all(not e.error for e in evals) else 1


if __name__ == "__main__":
    sys.exit(main())
