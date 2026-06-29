# reg-ingest

Parse legal documents to structured markdown and build an article-addressable index.

## What It Does

1. Reads a `.docx` or `.pdf` source file
2. Converts to markdown with article-level anchors (`### N straipsnis. Title`)
3. Builds a JSON index mapping each article label to its exact text span and character offsets

## Why Markdown

Markdown provides stable article anchors for citation and verification. It is NOT for token reduction — the text content is the same size. The structure enables the verify stage to look up cited articles by label.

## Article Index

The index at `index/{doc_id}.json` is the verification backbone. Each entry:

```json
{
  "article": "Art 16",
  "text": "### 16 straipsnis. ...\n...",
  "char_start": 12345,
  "char_end": 14567,
  "heading_path": ["TREČIASIS SKIRSNIS — ..."],
  "page": null,
  "para_index": 258
}
```

## Supported Formats

- `.docx` — via python-docx, paragraph-level parsing
- `.pdf` — via pymupdf, page text extraction with article pattern detection

## No Model Calls

This stage is entirely deterministic. It parses structure, it does not interpret content.
