"""Load documents as pages of text and verify quotes against them."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from .schemas import Citation

MAX_CHARS = 300_000
MIN_QUOTE_CHARS = 8


@dataclass
class Document:
    name: str
    pages: list[str]

    def as_prompt(self) -> str:
        body = "\n".join(f"[page {i}]\n{text}" for i, text in enumerate(self.pages, 1))
        return f"<document name={self.name!r}>\n{body}\n</document>"


def load(path: str | Path) -> Document:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages = [page.extract_text() or "" for page in PdfReader(path).pages]
        blank = [i for i, text in enumerate(pages, 1) if not text.strip()]
        if blank:
            # Silently skipping a page could hide an exclusion, so stop instead.
            raise ValueError(f"{path.name}: no text on page(s) {blank}. Run OCR first.")
    elif suffix in {".txt", ".md", ".csv"}:
        # A form feed marks a page break in plain-text files.
        pages = path.read_text(encoding="utf-8").split("\f")
    else:
        raise ValueError(f"{path.name}: unsupported file type {suffix!r}")
    if not any(p.strip() for p in pages):
        raise ValueError(f"{path.name}: document is empty")
    if sum(map(len, pages)) > MAX_CHARS:
        raise ValueError(f"{path.name}: over {MAX_CHARS} characters; split it first")
    return Document(path.name, pages)


def _normalise(text: str) -> str:
    return " ".join(text.split()).casefold()


def cite(doc: Document, quote: str | None) -> Citation | None:
    """Return a citation only if the quote really occurs in the document.

    Page and line numbers are computed here and never taken from the model.
    """
    if not quote or len(_normalise(quote)) < MIN_QUOTE_CHARS:
        return None
    words = quote.split()
    # Match across line breaks, but not inside a longer word or number.
    pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w|[.,]\d)"
    for page_no, text in enumerate(doc.pages, 1):
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return Citation(
                document=doc.name,
                page=page_no,
                line=text.count("\n", 0, match.start()) + 1,
                quote=" ".join(match.group(0).split()),
            )
    return None


def numbers_in(text: str) -> list[float]:
    return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]


def number_is_quoted(value: float, citation: Citation) -> bool:
    return any(abs(n - value) < 1e-6 for n in numbers_in(citation.quote))
