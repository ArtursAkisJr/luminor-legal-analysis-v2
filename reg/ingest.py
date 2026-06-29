"""Document ingestion stage stub."""

from __future__ import annotations

from reg.schema import IngestResult, Manifest


def ingest_document(doc: Manifest) -> IngestResult:
    """TODO(Claude): parse to markdown, build article index.

    Inputs:
        doc: Manifest row describing the source document and metadata.
    Outputs:
        IngestResult with paths to generated markdown and article index files.
    Side effects:
        Writes structured markdown to data/markdown and an exact article index to index.
        This stage is deterministic and does not call a model.
    """

    raise NotImplementedError("TODO(Claude): parse to markdown and build article index")

