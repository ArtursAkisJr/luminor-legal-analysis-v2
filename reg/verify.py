"""Cell verification stage stub."""

from __future__ import annotations

from reg.schema import Cell


def verify_cell(cell: Cell, index_path: str) -> Cell:
    """TODO(Claude): verify each source against the exact article index.

    Inputs:
        cell: Draft Cell produced by analyze.
        index_path: Path to the article index JSON produced by ingest.
    Outputs:
        Verified Cell with field statuses updated.
    Side effects:
        May call the configured verification model when implemented.
    """

    raise NotImplementedError("TODO(Claude): verify cell sources against article index")

