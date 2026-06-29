"""Full-document analysis stage stub."""

from __future__ import annotations

from reg.schema import Cell, Manifest


def analyze_document(markdown_path: str, doc: Manifest) -> Cell:
    """TODO(Claude): one full-context read of the whole doc -> Cell draft.

    Inputs:
        markdown_path: Path to the full markdown document produced by ingest.
        doc: Manifest row describing the source document and metadata.
    Outputs:
        Draft Cell covering all sectors with every claim cited.
    Side effects:
        Calls the configured analysis model when implemented.
    """

    raise NotImplementedError("TODO(Claude): analyze full document into draft cell")

