"""Read a document folder into plain text, page by page, plus tables for CSVs.

Supported: .pdf, .csv/.tsv, .txt/.md, .docx. Anything else, or anything we cannot read,
is skipped and reported (never silently dropped). Scanned PDFs with no text layer are
detected by word count and skipped with a clear reason.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .schemas import DocInfo, SkippedFile

logging.getLogger("pypdf").setLevel(logging.ERROR)  # pypdf is noisy about harmless font issues

MAX_FILE_MB = 50
MIN_WORDS = 20  # below this a PDF is almost certainly scanned images without text
CSV_SAMPLE_ROWS = 3


@dataclass
class Document:
    info: DocInfo
    pages: list[str] = field(default_factory=list)  # text per page (1 item for non-PDFs)
    header: list[str] = field(default_factory=list)  # CSV only
    rows: list[list[str]] = field(default_factory=list)  # CSV only
    path: Path | None = None

    @property
    def name(self) -> str:
        return self.info.name


@dataclass
class Corpus:
    folder: Path
    documents: list[Document]
    skipped: list[SkippedFile]

    def get(self, name: str) -> Document | None:
        return next((d for d in self.documents if d.name == name), None)


def load_folder(folder: str | Path) -> Corpus:
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"Document folder not found: {folder}")
    docs, skipped = [], []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = str(path.relative_to(folder))
        if path.name.startswith(".") or "/." in rel:
            continue  # hidden files such as .DS_Store
        if path.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            skipped.append(SkippedFile(name=rel, reason=f"larger than {MAX_FILE_MB} MB"))
            continue
        try:
            doc = _load_file(path, rel)
        except Exception as e:  # corrupt or encrypted file: report, keep going
            skipped.append(SkippedFile(name=rel, reason=f"could not read: {type(e).__name__}: {e}"))
            continue
        if isinstance(doc, SkippedFile):
            skipped.append(doc)
        else:
            doc.path = path
            docs.append(doc)
    return Corpus(folder=folder, documents=docs, skipped=skipped)


def _load_file(path: Path, rel: str) -> Document | SkippedFile:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _load_pdf(path, rel)
    if ext in (".csv", ".tsv"):
        return _load_csv(path, rel)
    if ext in (".txt", ".md", ".markdown"):
        text = path.read_text(encoding="utf-8", errors="replace")
        return _text_doc(rel, "text", [text])
    if ext == ".docx":
        import docx  # python-docx

        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            parts += [" | ".join(c.text for c in row.cells) for row in table.rows]
        return _text_doc(rel, "docx", ["\n".join(parts)])
    return SkippedFile(name=rel, reason=f"unsupported file type '{ext or 'none'}'")


def _load_pdf(path: Path, rel: str) -> Document | SkippedFile:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            return SkippedFile(name=rel, reason="encrypted PDF")
    pages = [_clean(p.extract_text() or "") for p in reader.pages]
    doc = _text_doc(rel, "pdf", pages)
    if doc.info.words < MIN_WORDS:
        return SkippedFile(name=rel, reason="no text layer (scanned PDF?); OCR is not supported")
    return doc


def _load_csv(path: Path, rel: str) -> Document | SkippedFile:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(raw[:5000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel
    table = [r for r in csv.reader(raw.splitlines(), dialect) if any(c.strip() for c in r)]
    if len(table) < 2:
        return SkippedFile(name=rel, reason="CSV has no data rows")
    header, rows = [h.strip() for h in table[0]], table[1:]
    info = DocInfo(name=rel, kind="csv", rows=len(rows), columns=header,
                   words=sum(len(" ".join(r).split()) for r in rows))
    return Document(info=info, pages=[csv_profile(rel, header, rows)], header=header, rows=rows)


def csv_profile(name: str, header: list[str], rows: list[list[str]]) -> str:
    """A short text description of a table, used for search and for the model to read."""
    lines = [f"Table '{name}' with {len(rows)} rows and {len(header)} columns. Every row can be "
             "searched and read with the csv_lookup tool; only a few example rows are shown here.",
             "Columns: " + ", ".join(header), "Example rows:"]
    for r in rows[:CSV_SAMPLE_ROWS]:
        lines.append("; ".join(f"{h}={v}" for h, v in zip(header, r) if v.strip()))
    return "\n".join(lines)


def _text_doc(rel: str, kind: str, pages: list[str]) -> Document:
    words = sum(len(p.split()) for p in pages)
    iso, evidence = find_document_date(" ".join(pages[:2]))
    info = DocInfo(name=rel, kind=kind, pages=len(pages) if kind == "pdf" else None,
                   words=words, date=iso, date_evidence=evidence)
    return Document(info=info, pages=pages)


def _clean(text: str) -> str:
    text = text.replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ---------------------------------------------------------------- document dates

_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
           "september", "october", "november", "december"]
_M = "|".join(_MONTHS)
_DATE_PATTERNS = [
    (re.compile(rf"\b(\d{{1,2}}) ({_M}) (\d{{4}})\b", re.I), ("d", "m", "y")),  # 7 July 2017
    (re.compile(rf"\b({_M}) (\d{{1,2}}),? (\d{{4}})\b", re.I), ("m", "d", "y")),  # July 7, 2017
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), ("y", "mm", "d")),  # 2017-07-07
]


def find_document_date(text: str) -> tuple[str | None, str | None]:
    """Guess a document's own date: the full date mentioned most often near its start.

    A document's adoption/publication date is usually repeated in its header, while dates
    it merely cites appear once. Returns (ISO date, matched text) or (None, None).
    """
    found: list[tuple[date, str]] = []
    for pattern, order in _DATE_PATTERNS:
        for m in pattern.finditer(text):
            parts = dict(zip(order, m.groups()))
            try:
                month = int(parts["mm"]) if "mm" in parts else _MONTHS.index(parts["m"].lower()) + 1
                found.append((date(int(parts["y"]), month, int(parts["d"])), m.group(0)))
            except (ValueError, KeyError):
                continue
    if not found:
        return None, None
    counts = Counter(d for d, _ in found)
    best = max(counts, key=lambda d: (counts[d], d))  # most repeated; ties -> the later one
    return best.isoformat(), next(t for d, t in found if d == best)


def conflict_rule(docs: list[DocInfo]) -> str:
    """The owner's rule: when documents disagree, the newer document wins."""
    dated = sorted((d for d in docs if d.date), key=lambda d: d.date, reverse=True)
    undated = [d.name for d in docs if not d.date]
    if not dated:
        return ("No document dates were found. When documents disagree, say that they "
                "disagree and quote both.")
    order = " > ".join(f"{d.name} ({d.date})" for d in dated)
    rule = f"When documents disagree, follow the newer document. Newest first: {order}."
    if undated:
        rule += (" Documents with no date (" + ", ".join(undated) + "): if they disagree with "
                 "another document, say that the documents disagree and quote both.")
    return rule
