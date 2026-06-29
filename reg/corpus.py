"""Corpus indexing, enrichment, and search — MVP pass-through.

For the prototype, enrich_cell returns the cell unchanged and index_document
is a no-op. The cross-document vector layer will be implemented when needed
for multi-document analysis runs.
"""

from __future__ import annotations

import logging

from reg.schema import Cell, Manifest

logger = logging.getLogger(__name__)


def index_document(doc: Manifest, markdown_path: str) -> None:
    """Index a document into the cross-document corpus store.

    MVP: no-op. Will embed and store when the corpus layer is needed.
    """
    logger.debug("corpus.index_document: skipped (MVP pass-through) for %s", doc.doc_id)


def enrich_cell(cell: Cell) -> Cell:
    """Attach cross-document pointers for deferred questions.

    MVP: returns the cell unchanged with phase updated to 'enriched'.
    """
    logger.debug("corpus.enrich_cell: pass-through (MVP) for %s", cell.cell_id)
    return cell.model_copy(
        update={
            "provenance": cell.provenance.model_copy(update={"phase": "enriched"}),
        }
    )


def search(query: str, k: int = 8) -> list:
    """Analyst free-text search over the corpus store.

    MVP: returns empty results.
    """
    logger.debug("corpus.search: not implemented (MVP), returning empty for query=%s", query)
    return []
