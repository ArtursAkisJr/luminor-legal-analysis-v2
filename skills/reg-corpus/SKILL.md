# reg-corpus

Cross-document vector layer for enrichment and analyst search.

## Role

The corpus layer is NOT the reader. It serves three purposes:

1. **Cross-instrument router** — When one law defers to another (tax treatment, fund eligibility), find the secondary instrument
2. **Completeness sweep** — Semantic search for concept words the question-driven pass might have missed
3. **Analyst search** — Free-text search across all documents ("show me every place penalties are defined for energy-intensive manufacturers across all four jurisdictions")

## MVP Status

Currently a pass-through. `enrich_cell` returns the cell unchanged, `search` returns empty results. The full implementation will use embeddings stored in `store/` for cross-document lookups when processing the full 40-document corpus.

## When Implemented

- `index_document`: chunk + embed into the cross-doc store
- `enrich_cell`: for deferred questions, search corpus for secondary instruments, attach as pointers (not auto-answers)
- `search`: analyst free-text search
