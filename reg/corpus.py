"""Corpus indexing, enrichment, and search stubs."""

from __future__ import annotations

from reg.schema import Cell, Manifest


def index_document(doc: Manifest, markdown_path: str) -> None:
    """TODO(Claude): chunk and embed into the cross-document corpus store.

    Inputs:
        doc: Manifest row describing the source document and metadata.
        markdown_path: Path to the full markdown document produced by ingest.
    Outputs:
        None.
    Side effects:
        Writes embeddings or corpus records to the configured store.
    """

    raise NotImplementedError("TODO(Claude): index document in corpus store")


def enrich_cell(cell: Cell) -> Cell:
    """TODO(Claude): attach cross-document pointers for deferred questions.

    Inputs:
        cell: Verified Cell.
    Outputs:
        Enriched Cell with pointers where secondary instruments are relevant.
    Side effects:
        Searches the corpus store when implemented.
    """

    raise NotImplementedError("TODO(Claude): enrich cell from corpus references")


def search(query: str, k: int = 8) -> list:
    """TODO(Claude): analyst free-text search over the corpus store.

    Inputs:
        query: Analyst search string.
        k: Maximum number of search results to return.
    Outputs:
        A list of corpus search result records.
    Side effects:
        Reads from the configured corpus store.
    """

    raise NotImplementedError("TODO(Claude): search corpus store")

