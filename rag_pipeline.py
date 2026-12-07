"""
RAG Pipeline for Academic Assignment Evaluation System.

Provides local, persistent vector storage and semantic retrieval of
course notes, lecture PDFs, and reference materials using Sentence Transformers
and ChromaDB.

Workflow:
Reference Documents -> Text Extraction -> Overlapping Chunking ->
Local Embeddings -> ChromaDB Persistence -> Context Retrieval -> Rubric Evaluation

Guiding Principle:
Retrieved context serves strictly as supporting evidence. The approved rubric
remains the primary scoring authority.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure UTF-8 output on Windows consoles to prevent cp1252 charmap encoding errors
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import chromadb
from chromadb.api.models.Collection import Collection


class HashingEmbeddingFunction:
    """
    Deterministic, dependency-free bag-of-words embedder (384-d, L2-normalised).

    TEST / OFFLINE USE ONLY. It has no semantic understanding beyond shared
    vocabulary, so it must never be used for real grading runs. It exists so the
    test-suite and CI can exercise ingestion, retrieval and citation logic on
    machines that cannot download the MiniLM model.
    """

    DIM = 384

    def __call__(self, input: List[str]) -> List[List[float]]:  # noqa: A002 (chroma API)
        vectors: List[List[float]] = []
        for text in input:
            vec = [0.0] * self.DIM
            for token in re.findall(r"[a-z0-9]+", text.lower()):
                idx = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % self.DIM
                vec[idx] += 1.0
            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            vectors.append([x / norm for x in vec])
        return vectors

    # --- Chroma >=1.0 embedding-function protocol -------------------------
    @staticmethod
    def name() -> str:
        return "hashing-bow-test-only"

    def get_config(self) -> Dict[str, Any]:
        return {}

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> "HashingEmbeddingFunction":
        return HashingEmbeddingFunction()

    def embed_query(self, input: List[str]) -> List[List[float]]:  # noqa: A002
        return self(input)

    def default_space(self) -> str:
        return "cosine"

    def supported_spaces(self) -> List[str]:
        return ["cosine", "l2", "ip"]

    def is_legacy(self) -> bool:
        return False


def _log(msg: str) -> None:
    print(msg, file=sys.stderr)


def get_embedding_function(model_name: str = "all-MiniLM-L6-v2", backend: Optional[str] = None):
    """Backward-compatible wrapper: returns only the embedding function."""
    return build_embedder(model_name=model_name, backend=backend)[0]


def build_embedder(
    model_name: str = "all-MiniLM-L6-v2",
    backend: Optional[str] = None,
) -> Tuple[Any, str]:
    """
    Returns ``(embedding_function, label)``.

    ``backend`` (or the ``RAG_EMBEDDER`` environment variable) selects:

    - ``"auto"`` (default): try Sentence-Transformers (PyTorch); if that fails
      (e.g. Windows Application Control blocks the native DLLs), fall back to
      Chroma's ONNX build of the same all-MiniLM-L6-v2 weights. The fallback is
      **logged to stderr** and reflected in the returned label, which the
      pipeline records in the collection metadata so a database built with one
      backend is never silently queried with another.
    - ``"sentence-transformers"`` / ``"onnx"``: force one backend, no fallback.
    - ``"hashing"``: test-only offline embedder (see ``HashingEmbeddingFunction``).
    """
    backend = (backend or os.environ.get("RAG_EMBEDDER") or "auto").lower()
    from chromadb.utils import embedding_functions

    if backend == "hashing":
        return HashingEmbeddingFunction(), "hashing-bow-test-only"

    if backend == "onnx":
        return embedding_functions.DefaultEmbeddingFunction(), f"onnx:{model_name}"

    if backend in ("sentence-transformers", "st"):
        fn = embedding_functions.SentenceTransformerEmbeddingFunction(model_name=model_name)
        fn(["probe"])
        return fn, f"sentence-transformers:{model_name}"

    if backend != "auto":
        raise ValueError(f"Unknown embedder backend: {backend!r}")

    try:
        fn = embedding_functions.SentenceTransformerEmbeddingFunction(model_name=model_name)
        fn(["probe"])  # verifies the native libraries actually load
        return fn, f"sentence-transformers:{model_name}"
    except Exception as exc:
        _log(
            f"[!] Sentence-Transformers unavailable ({type(exc).__name__}: {str(exc)[:120]}); "
            "falling back to the ONNX build of all-MiniLM-L6-v2."
        )
        return embedding_functions.DefaultEmbeddingFunction(), f"onnx:{model_name}"


def load_document(file_path: str | Path) -> List[Dict[str, Any]]:
    """
    Loads text from a single document file (.pdf, .txt, .md, .markdown).
    
    Returns a list of document units with keys:
    - 'text': string content
    - 'source': basename of the file
    - 'file_path': absolute or relative string path
    - 'page': integer page number (1-indexed for PDF; 1 for text/markdown)
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Reference file not found: {path}")

    ext = path.suffix.lower()
    source_name = path.name
    results: List[Dict[str, Any]] = []

    if ext == ".pdf":
        try:
            import pypdf
            reader = pypdf.PdfReader(str(path))
            for page_idx, page in enumerate(reader.pages, start=1):
                try:
                    page_text = page.extract_text() or ""
                except Exception:
                    page_text = ""
                cleaned_text = page_text.strip()
                if cleaned_text:
                    results.append({
                        "text": cleaned_text,
                        "source": source_name,
                        "file_path": str(path.as_posix()),
                        "page": page_idx
                    })
        except Exception as e:
            print(f"[!] Warning: Failed to parse PDF {path.name}: {e}", file=sys.stderr)

    elif ext in [".txt", ".md", ".markdown"]:
        content = ""
        for encoding in ("utf-8", "utf-8-sig", "latin-1"):
            try:
                content = path.read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue

        cleaned_text = content.strip()
        if cleaned_text:
            results.append({
                "text": cleaned_text,
                "source": source_name,
                "file_path": str(path.as_posix()),
                "page": 1
            })
    else:
        # Unsupported format, return empty list
        pass

    return results


def load_reference_materials(directory_path: str | Path) -> List[Dict[str, Any]]:
    """
    Loads all supported reference documents (.pdf, .txt, .md, .markdown)
    from the specified directory.
    """
    dir_path = Path(directory_path)
    if not dir_path.exists():
        raise FileNotFoundError(f"Reference materials directory not found: {dir_path}")

    documents: List[Dict[str, Any]] = []
    valid_extensions = {".pdf", ".txt", ".md", ".markdown"}

    for item in sorted(dir_path.iterdir()):
        if item.is_file() and item.suffix.lower() in valid_extensions:
            docs = load_document(item)
            documents.extend(docs)

    return documents


def split_text_overlapping(
    text: str, chunk_size: int = 500, chunk_overlap: int = 100
) -> List[str]:
    """
    Splits text into overlapping chunks of approximately chunk_size characters,
    respecting paragraph or sentence boundaries where possible.
    """
    if not text:
        return []

    # Defensive bounds checking on chunk parameters
    chunk_size = max(chunk_size, 50)
    chunk_overlap = max(0, min(chunk_overlap, chunk_size - 10))

    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    text_len = len(text)
    step = max(chunk_size - chunk_overlap, 1)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        
        # If we haven't reached the end, try to break at a natural boundary (newline or period)
        if end < text_len:
            # Look backwards from end up to (chunk_size // 4) chars for a clean boundary
            boundary_found = -1
            boundary_window = text[max(start, end - 120):end]
            
            # Prefer double newline, single newline, or sentence end
            for delim in ("\n\n", "\n", ". "):
                last_pos = boundary_window.rfind(delim)
                if last_pos != -1:
                    boundary_found = max(start, end - 120) + last_pos + len(delim)
                    break

            if boundary_found > start + (chunk_size // 2):
                end = boundary_found

        chunk_str = text[start:end].strip()
        if chunk_str:
            chunks.append(chunk_str)

        if end >= text_len:
            break

        start = start + step
        # Guard against zero progress
        if start <= 0 or start >= text_len:
            break

    return chunks


_HEADING_PATTERNS = (
    re.compile(r"^#{1,6}\s+(?P<h>.+?)\s*#*$"),                       # markdown heading
    re.compile(r"^(?P<h>\d+(?:\.\d+)*[.)]\s+[A-Za-z][^\n]{2,80})$"),     # "1. The Classic EOQ Model"
    re.compile(r"^(?P<h>[A-Z][A-Z0-9 &:,\-]{8,90})$"),                # ALL-CAPS title line
)


def split_into_sections(text: str) -> List[Tuple[str, str]]:
    """
    Splits a document into ``(heading, body)`` sections so that citations to
    unpaginated files (.md/.txt, which are always "page 1") can still point at
    a meaningful location. Text before the first heading gets heading "".
    """
    sections: List[Tuple[str, List[str]]] = [("", [])]
    for line in text.splitlines():
        stripped = line.strip()
        heading = None
        if stripped:
            for pat in _HEADING_PATTERNS:
                m = pat.match(stripped)
                if m:
                    heading = m.group("h").strip().rstrip(":")
                    break
        if heading:
            sections.append((heading, [line]))
        else:
            sections[-1][1].append(line)
    out = [(h, "\n".join(body).strip()) for h, body in sections]
    return [(h, b) for h, b in out if b]


def chunk_documents(
    documents: List[Dict[str, Any]],
    chunk_size: int = 500,
    chunk_overlap: int = 100
) -> List[Dict[str, Any]]:
    """
    Converts document units into chunk records with detailed metadata and unique IDs.
    Chunks never straddle a section boundary and carry the section heading.
    """
    all_chunks: List[Dict[str, Any]] = []
    for doc in documents:
        source = doc["source"]
        page = doc.get("page", 1)
        file_path = doc.get("file_path", "")
        is_pdf = source.lower().endswith(".pdf")

        pieces: List[Tuple[str, str]] = []  # (section, text)
        for heading, body in split_into_sections(doc["text"]) or [("", doc["text"])]:
            for piece in split_text_overlapping(body, chunk_size, chunk_overlap):
                pieces.append((heading, piece))

        total_pieces = len(pieces)
        clean_source = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", source)
        for idx, (heading, piece) in enumerate(pieces, start=1):
            all_chunks.append({
                "id": f"{clean_source}_p{page}_c{idx}",
                "text": piece,
                "metadata": {
                    "source": source,
                    "page": int(page),
                    "page_kind": "pdf-page" if is_pdf else "unpaginated",
                    "section": heading,
                    "file_path": file_path,
                    "chunk_index": idx,
                    "total_chunks": total_pieces,
                },
            })
    return all_chunks


def format_citation(source: str, page: Any, section: str = "", page_kind: str = "pdf-page") -> str:
    """Human-readable, honest location label for a chunk."""
    if page_kind == "unpaginated":
        return f"{source} (unpaginated; section: {section})" if section else f"{source} (unpaginated)"
    return f"{source} (page {page})"


class RAGPipeline:
    """
    Manages persistent local vector database indexing and retrieval
    for academic reference materials.

    The collection is created in **cosine** space and stamped with the embedder
    that built it. Opening a database that was built with a different space or
    embedder raises ``CollectionMismatchError`` instead of silently returning
    scores that mean something different; call ``reset()`` (or ingest with
    ``--reindex``) to rebuild it.
    """

    SPACE = "cosine"

    class CollectionMismatchError(RuntimeError):
        pass

    def __init__(
        self,
        persist_directory: str = "chroma_db",
        collection_name: str = "course_reference_materials",
        model_name: str = "all-MiniLM-L6-v2",
        embedder: Optional[str] = None,
        embedding_function: Any = None,
        embedder_label: Optional[str] = None,
    ):
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self.model_name = model_name

        os.makedirs(self.persist_directory, exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.persist_directory)

        if embedding_function is not None:
            self.embedding_function = embedding_function
            self.embedder_label = embedder_label or type(embedding_function).__name__
        else:
            self.embedding_function, self.embedder_label = build_embedder(
                model_name=self.model_name, backend=embedder
            )

        self.collection: Collection = self._open_collection()

    # ------------------------------------------------------------------ setup
    def _open_collection(self) -> Collection:
        try:
            collection = self.client.get_or_create_collection(
                name=self.collection_name,
                embedding_function=self.embedding_function,
                metadata={
                    "description": "Approved course notes, lecture PDFs, and references",
                    "hnsw:space": self.SPACE,
                    "embedder": self.embedder_label,
                },
            )
        except ValueError as exc:  # Chroma >=1.0: persisted embedder differs from the one supplied
            raise self.CollectionMismatchError(
                f"Collection '{self.collection_name}' was built with a different embedding "
                f"function than '{self.embedder_label}'. Rebuild it with "
                f"`python rag_pipeline.py ingest --reindex`. ({exc})"
            ) from exc

        meta = collection.metadata or {}
        if meta.get("hnsw:space", "l2") != self.SPACE:
            raise self.CollectionMismatchError(
                f"Collection '{self.collection_name}' uses '{meta.get('hnsw:space', 'l2')}' distance, "
                f"but similarity scores here assume '{self.SPACE}'. Rebuild it with "
                f"`python rag_pipeline.py ingest --reindex`."
            )
        built_with = meta.get("embedder")
        if collection.count() > 0 and built_with and built_with != self.embedder_label:
            raise self.CollectionMismatchError(
                f"Collection was built with embedder '{built_with}' but this run uses "
                f"'{self.embedder_label}'. Rebuild it with `python rag_pipeline.py ingest --reindex`."
            )
        return collection

    def reset(self) -> None:
        """Deletes and recreates the collection (what ``--reindex`` really means)."""
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass
        self.collection = self._open_collection()

    # -------------------------------------------------------------- ingestion
    def ingest_directory(
        self,
        directory_path: str = "Data/reference_materials",
        chunk_size: int = 500,
        chunk_overlap: int = 100,
        prune: bool = True,
    ) -> Dict[str, Any]:
        """
        Loads all reference files, splits them into overlapping chunks,
        and stores them in persistent local ChromaDB.

        With ``prune=True`` (default) the directory is the source of truth:
        chunks of deleted files, or chunks that no longer exist because a file
        shrank, are removed so they can never be retrieved and cited.
        """
        docs = load_reference_materials(directory_path)

        if not docs:
            return {
                "status": "EMPTY",
                "message": f"No supported reference documents found in {directory_path}",
                "chunks_ingested": 0,
                "files": []
            }

        chunks = chunk_documents(docs, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        if not chunks:
            return {
                "status": "EMPTY",
                "message": "Documents contained no extractable text chunks",
                "chunks_ingested": 0,
                "files": []
            }

        ids = [c["id"] for c in chunks]
        documents = [c["text"] for c in chunks]
        metadatas = [c["metadata"] for c in chunks]

        # ChromaDB upsert handles additions and updates idempotently
        self.collection.upsert(ids=ids, documents=documents, metadatas=metadatas)

        pruned = 0
        if prune:
            keep = set(ids)
            existing = self.collection.get(include=[])["ids"]
            stale = [i for i in existing if i not in keep]
            if stale:
                self.collection.delete(ids=stale)
                pruned = len(stale)

        unique_files = sorted(list({c["metadata"]["source"] for c in chunks}))

        return {
            "status": "SUCCESS",
            "message": f"Successfully ingested {len(chunks)} chunks into ChromaDB",
            "chunks_ingested": len(chunks),
            "chunks_pruned": pruned,
            "files": unique_files,
            "collection_count": self.collection.count(),
            "embedder": self.embedder_label,
        }

    # -------------------------------------------------------------- retrieval
    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        where_filter: Optional[Dict[str, Any]] = None,
        min_similarity: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieves the top_k most relevant chunks for a given query.

        Each result contains:
        - 'id': ChromaDB chunk id (stable; use it to verify citations)
        - 'content': text chunk
        - 'source': reference filename
        - 'page': page number (PDF pages are real; .md/.txt are always 1)
        - 'section': nearest preceding heading (useful for unpaginated files)
        - 'citation': human-readable location label
        - 'distance': cosine distance (0 = identical, 1 = orthogonal)
        - 'similarity_score': 1 - distance, i.e. true cosine similarity
        - 'metadata': complete chunk metadata
        """
        total_items = self.collection.count()
        if total_items == 0 or top_k <= 0:
            return []

        actual_k = max(1, min(top_k, total_items))

        query_args: Dict[str, Any] = {"query_texts": [query], "n_results": actual_k}
        if where_filter:
            query_args["where"] = where_filter

        results = self.collection.query(**query_args)

        retrieved: List[Dict[str, Any]] = []
        if results and results.get("documents") and results["documents"][0]:
            docs = results["documents"][0]
            ids = results["ids"][0]
            metas = results["metadatas"][0] if results.get("metadatas") else [{}] * len(docs)
            dists = results["distances"][0] if results.get("distances") else [None] * len(docs)

            for chunk_id, doc_text, meta, dist in zip(ids, docs, metas, dists):
                meta = meta or {}
                sim_score = round(1.0 - dist, 4) if dist is not None else None
                if min_similarity is not None and (sim_score is None or sim_score < min_similarity):
                    continue
                retrieved.append({
                    "id": chunk_id,
                    "content": doc_text,
                    "source": meta.get("source", "Unknown Reference"),
                    "page": meta.get("page", 1),
                    "section": meta.get("section", ""),
                    "citation": format_citation(
                        meta.get("source", "Unknown Reference"),
                        meta.get("page", 1),
                        meta.get("section", ""),
                        meta.get("page_kind", "pdf-page"),
                    ),
                    "distance": dist,
                    "similarity_score": sim_score,
                    "metadata": meta
                })

        return retrieved

    def retrieve_for_rubric_evaluation(
        self,
        question_title: str,
        criterion_text: str,
        top_k: int = 3,
        min_similarity: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Retrieves supporting academic reference context for a specific rubric criterion.

        Enforces the principle that retrieved context is supporting evidence only,
        and flags if no relevant reference context is found.
        """
        query = f"{question_title}: {criterion_text}"
        chunks = self.retrieve(query=query, top_k=top_k, min_similarity=min_similarity)

        if not chunks:
            return {
                "question": question_title,
                "criterion": criterion_text,
                "status": "UNAVAILABLE",
                "message": "Context Limitation: No specific reference context available in course database. Evaluated strictly against approved rubric.",
                "chunks": []
            }

        return {
            "question": question_title,
            "criterion": criterion_text,
            "status": "AVAILABLE",
            "message": "Supporting reference context retrieved.",
            "chunks": chunks
        }

    def format_context_for_prompt(self, chunks: List[Dict[str, Any]]) -> str:
        """
        Formats retrieved chunks into clear, cited text suitable for inclusion
        in the rubric-evaluation stage.
        """
        if not chunks:
            return "No supporting reference context available in course database. Scoring strictly based on rubric."

        lines: List[str] = [
            "### Retrieved Reference Material (Supporting Evidence Only)",
            "> NOTE: The approved rubric remains the primary scoring authority. "
            "Use retrieved context only as supporting academic evidence.\n"
        ]

        for i, chunk in enumerate(chunks, start=1):
            source = chunk.get("source", "Reference")
            page = chunk.get("page", 1)
            content = chunk.get("content", "").replace("\n", " ").strip()
            section = chunk.get("section", "")
            where = f" | Section: {section}" if section else ""
            lines.append(f"[{i}] Source: `{source}` | Page: {page}{where}")
            lines.append(f'    "{content}"\n')

        return "\n".join(lines)


# Standalone functions for external modules
_default_pipeline: Optional[RAGPipeline] = None


def get_pipeline(
    persist_directory: str = "chroma_db",
    collection_name: str = "course_reference_materials"
) -> RAGPipeline:
    """Returns a singleton or configured RAGPipeline instance."""
    global _default_pipeline
    if (
        _default_pipeline is None
        or _default_pipeline.persist_directory != persist_directory
        or _default_pipeline.collection_name != collection_name
    ):
        _default_pipeline = RAGPipeline(
            persist_directory=persist_directory,
            collection_name=collection_name
        )
    return _default_pipeline


def ingest_reference_materials(
    directory_path: str = "Data/reference_materials",
    persist_directory: str = "chroma_db"
) -> Dict[str, Any]:
    """Ingests all files from the reference materials directory."""
    pipeline = get_pipeline(persist_directory=persist_directory)
    return pipeline.ingest_directory(directory_path=directory_path)


def retrieve_context(
    query: str,
    top_k: int = 4,
    persist_directory: str = "chroma_db"
) -> List[Dict[str, Any]]:
    """Retrieves top_k context chunks for a query."""
    pipeline = get_pipeline(persist_directory=persist_directory)
    return pipeline.retrieve(query=query, top_k=top_k)


def main():
    parser = argparse.ArgumentParser(
        description="RAG Pipeline for Assignment Evaluation System"
    )
    subparsers = parser.add_subparsers(dest="command", help="Sub-commands")

    # Ingest command
    ingest_parser = subparsers.add_parser("ingest", help="Ingest reference materials")
    ingest_parser.add_argument(
        "--data-dir",
        default="Data/reference_materials",
        help="Path to reference materials folder (default: Data/reference_materials)"
    )
    ingest_parser.add_argument(
        "--db-dir",
        default="chroma_db",
        help="Path to ChromaDB persistent storage (default: chroma_db)"
    )
    ingest_parser.add_argument(
        "--reindex",
        action="store_true",
        help="Delete the existing collection and rebuild it from scratch"
    )
    ingest_parser.add_argument(
        "--embedder",
        default=None,
        choices=["auto", "sentence-transformers", "onnx", "hashing"],
        help="Embedding backend (default: auto; 'hashing' is a test-only offline embedder)"
    )

    # Query command
    query_parser = subparsers.add_parser("query", help="Retrieve relevant chunks for a query")
    query_parser.add_argument("query_text", type=str, help="Search query")
    query_parser.add_argument(
        "--top-k",
        type=int,
        default=4,
        help="Number of chunks to retrieve (default: 4)"
    )
    query_parser.add_argument(
        "--db-dir",
        default="chroma_db",
        help="Path to ChromaDB persistent storage (default: chroma_db)"
    )
    query_parser.add_argument(
        "--embedder",
        default=None,
        choices=["auto", "sentence-transformers", "onnx", "hashing"],
        help="Must match the backend the database was built with"
    )

    args = parser.parse_args()

    if args.command == "ingest":
        print(f"[*] Ingesting reference materials from: {args.data_dir}")
        pipeline = RAGPipeline(persist_directory=args.db_dir, embedder=args.embedder)
        if args.reindex:
            pipeline.reset()
            print("[*] Existing collection deleted and recreated (--reindex).")
        summary = pipeline.ingest_directory(directory_path=args.data_dir)
        print(f"[+] Status: {summary['status']}")
        print(f"[+] Embedder: {pipeline.embedder_label}")
        print(f"[+] Ingested Chunks: {summary.get('chunks_ingested', 0)}")
        print(f"[+] Pruned Stale Chunks: {summary.get('chunks_pruned', 0)}")
        print(f"[+] Files: {', '.join(summary.get('files', []))}")
        print(f"[+] Total Collection Count: {summary.get('collection_count', 0)}")

    elif args.command == "query":
        print(f"[*] Querying ChromaDB for: '{args.query_text}' (top {args.top_k})")
        pipeline = RAGPipeline(persist_directory=args.db_dir, embedder=args.embedder)
        results = pipeline.retrieve(query=args.query_text, top_k=args.top_k)

        if not results:
            print("[-] No relevant chunks found.")
            return

        for idx, res in enumerate(results, start=1):
            print(f"\n--- Result {idx} ---")
            print(f"Source: {res['citation']}")
            if res.get('similarity_score') is not None:
                print(f"Cosine Similarity: {res['similarity_score']}")
            print(f"Content:\n{res['content']}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
