"""Text normalisation and quote-grounding helpers."""
from __future__ import annotations

import re
from typing import List

_MD_ESCAPE = re.compile(r"\\([#*_\-`>\[\]()!.+~|{}])")


def normalize_markdown(text: str) -> str:
    """CRLF -> LF, strip backslash escapes (``\\#``, ``\\*\\*``, ``1\\.``), collapse blank runs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    text = _MD_ESCAPE.sub(r"\1", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def canon(s: str) -> str:
    """Canonical form for substring comparison (case, spacing, quote/dash/ellipsis variants)."""
    s = s.replace("\u2026", "...").replace("\u2019", "'").replace("\u2018", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"\*\*|__", "", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in_text(quote: str, text: str, min_fragment: int = 4) -> bool:
    """
    True iff every ``...``-separated fragment of ``quote`` occurs verbatim in ``text``
    (after canonicalisation) and at least one non-trivial fragment exists.
    """
    hay = canon(text)
    q = canon(quote).strip(" '\"")
    fragments = [f.strip(" '\"") for f in q.split("...")]
    fragments = [f for f in fragments if f]
    if not fragments or all(len(f) < min_fragment for f in fragments):
        return False
    return all(f in hay for f in fragments)


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u20b9\u221a(\"'])")


def split_sentences(text: str) -> List[str]:
    """Paragraph- and sentence-level split; every returned item is a verbatim substring of ``text``."""
    out: List[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        out.extend(s.strip() for s in _SENT_SPLIT.split(para) if s.strip())
    return out


def split_paragraphs(text: str) -> List[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", text))
