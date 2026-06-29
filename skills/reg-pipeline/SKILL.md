# reg-pipeline

Orchestration skill for the regulation impact analysis pipeline.

## Overview

Processes legal documents through a five-stage gated pipeline, one fresh context per document, parallel across documents:

```
ingest -> analyze -> verify -> enrich -> render
```

## Rules

- **Parallel across documents, coherent within a document.** Each document gets its own worker with a fresh context window. Never split the question battery across parallel sub-agents for one document.
- **Each worker is independently retryable.** A transient failure re-runs that one document, not the batch.
- **Concurrency is bounded.** Default 1, raised via `CONCURRENCY` env var.
- **The Cell JSON is the contract.** Every stage reads and writes Cell objects. The Cell is written to disk after verify and after enrich.

## Stages

| Stage | Purpose | Model? |
|-------|---------|--------|
| ingest | Parse docx/pdf to markdown + article index | No |
| analyze | Full-context read → Cell draft | Yes (Opus) |
| verify | Citation check: claim vs article text | Yes (Opus) |
| enrich | Cross-doc pointers for deferred questions | Optional |
| render | Cell → Excel matrix row + lawyer view | No |

## Entry Points

- `make run-one DOC_ID=<id>` — process a single document
- `make run-all` — fan out over the full manifest
- `make dry-run` — validate manifest, print planned stages, no model calls
