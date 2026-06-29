"""Document ingestion: parse to markdown and build article-addressable index."""

from __future__ import annotations

import json
import re
from pathlib import Path

from docx import Document as DocxDocument

from reg.config import settings
from reg.schema import ArticleIndexEntry, IngestResult, Manifest


# Pattern for Lithuanian article headings: "1 straipsnis.", "201 straipsnis.", etc.
_ARTICLE_RE = re.compile(
    r"^(\d+\d*)\s*straipsnis\.\s*(.*)",
    re.IGNORECASE,
)

# Pattern for chapter/section headings (SKIRSNIS = section, SKYRIUS = chapter)
_CHAPTER_RE = re.compile(
    r"^(PIRMASIS|ANTRASIS|TREČIASIS|KETVIRTASIS|PENKTASIS|ŠEŠTASIS|"
    r"SEPTINTASIS|AŠTUNTASIS|DEVINTASIS|DEŠIMTASIS|I{1,3}V?|VI{0,3}|"
    r"IX|X{1,3}I{0,3}V?)\s+SKIRSNIS",
    re.IGNORECASE,
)


def _parse_docx_to_markdown(doc_path: Path) -> str:
    """Convert a .docx file to structured markdown with article anchors."""
    doc = DocxDocument(str(doc_path))
    lines: list[str] = []
    current_chapter: str | None = None

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            lines.append("")
            continue

        # Check for chapter/section heading
        if _CHAPTER_RE.match(text):
            current_chapter = text
            lines.append(f"## {text}")
            continue

        # Check for chapter title (line after chapter heading, typically ALL CAPS short text)
        if current_chapter and lines and lines[-1].startswith("## "):
            # The next non-empty line after a SKIRSNIS heading is the chapter title
            if text.isupper() and len(text) < 200:
                lines[-1] = f"## {current_chapter} — {text}"
                current_chapter = None
                continue
            current_chapter = None

        # Check for article heading
        m = _ARTICLE_RE.match(text)
        if m:
            art_num = m.group(1)
            art_title = m.group(2).strip()
            # Create an anchor for the article
            lines.append(f"### {art_num} straipsnis. {art_title}")
            continue

        # Regular paragraph
        lines.append(text)

    return "\n".join(lines)


def _build_article_index(markdown: str, doc_id: str) -> list[ArticleIndexEntry]:
    """Build an article-addressable index from structured markdown.

    Each entry maps an article label to its exact text span and character offsets.
    """
    entries: list[ArticleIndexEntry] = []
    heading_path: list[str] = []

    # Split into lines and find article boundaries
    article_starts: list[tuple[int, str, str, int]] = []  # (char_offset, art_label, heading, line_idx)

    char_offset = 0
    lines = markdown.split("\n")
    for line_idx, line in enumerate(lines):
        # Track chapter headings
        if line.startswith("## "):
            heading_path = [line[3:].strip()]

        # Track article headings
        m = re.match(r"^### (\d+\d*)\s*straipsnis\.\s*(.*)", line)
        if m:
            art_num = m.group(1)
            art_title = m.group(2).strip()
            label = f"Art {art_num}"
            article_starts.append((char_offset, label, line, line_idx))

        char_offset += len(line) + 1  # +1 for newline

    # Build entries: each article spans from its heading to the next article heading
    for i, (start_offset, label, heading, line_idx) in enumerate(article_starts):
        if i + 1 < len(article_starts):
            end_offset = article_starts[i + 1][0]
        else:
            end_offset = len(markdown)

        article_text = markdown[start_offset:end_offset].strip()

        # Find which chapter this article is under
        current_heading_path: list[str] = []
        for ln in lines[:line_idx]:
            if ln.startswith("## "):
                current_heading_path = [ln[3:].strip()]

        entries.append(
            ArticleIndexEntry(
                article=label,
                text=article_text,
                char_start=start_offset,
                char_end=end_offset,
                heading_path=current_heading_path,
                page=None,
                para_index=line_idx,
            )
        )

    return entries


def _parse_pdf_to_markdown(doc_path: Path) -> str:
    """Convert a PDF file to markdown. Uses pymupdf."""
    import fitz  # pymupdf

    doc = fitz.open(str(doc_path))
    lines: list[str] = []
    for page in doc:
        text = page.get_text("text")
        lines.append(text)
    doc.close()

    raw = "\n\n".join(lines)

    # Apply the same article heading detection
    result_lines: list[str] = []
    for line in raw.split("\n"):
        stripped = line.strip()
        if not stripped:
            result_lines.append("")
            continue
        m = _ARTICLE_RE.match(stripped)
        if m:
            art_num = m.group(1)
            art_title = m.group(2).strip()
            result_lines.append(f"### {art_num} straipsnis. {art_title}")
        elif _CHAPTER_RE.match(stripped):
            result_lines.append(f"## {stripped}")
        else:
            result_lines.append(stripped)

    return "\n".join(result_lines)


def ingest_document(doc: Manifest) -> IngestResult:
    """Parse document to markdown and build article-addressable index.

    Inputs:
        doc: Manifest row describing the source document and metadata.
    Outputs:
        IngestResult with paths to generated markdown and article index files.
    Side effects:
        Writes structured markdown to data/markdown/ and an exact article index to index/.
        This stage is deterministic and does not call a model.
    """
    # Resolve source path
    source = Path(doc.path)
    if not source.is_absolute():
        from reg.config import PROJECT_ROOT
        source = PROJECT_ROOT / source

    if not source.exists():
        raise FileNotFoundError(f"Source document not found: {source}")

    # Parse to markdown
    if doc.source_type == "docx":
        markdown = _parse_docx_to_markdown(source)
    elif doc.source_type == "pdf":
        markdown = _parse_pdf_to_markdown(source)
    else:
        raise ValueError(f"Unsupported source type: {doc.source_type}")

    # Write markdown
    md_path = settings.markdown_dir / f"{doc.doc_id}.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(markdown, encoding="utf-8")

    # Build and write article index
    index_entries = _build_article_index(markdown, doc.doc_id)
    idx_path = settings.index_dir / f"{doc.doc_id}.json"
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_data = [entry.model_dump() for entry in index_entries]
    idx_path.write_text(json.dumps(idx_data, indent=2, ensure_ascii=False), encoding="utf-8")

    return IngestResult(
        doc_id=doc.doc_id,
        markdown_path=str(md_path),
        index_path=str(idx_path),
        metadata={
            "source_path": str(source),
            "article_count": len(index_entries),
            "markdown_chars": len(markdown),
        },
    )
