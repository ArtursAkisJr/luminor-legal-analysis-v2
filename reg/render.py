"""Rendering stage stubs."""

from __future__ import annotations

from pathlib import Path

from reg.schema import Cell, RenderResult


def render_cell(cell: Cell) -> RenderResult:
    """TODO(Claude): write the matrix row and lawyer verification view.

    Inputs:
        cell: Verified or enriched Cell for one document.
    Outputs:
        RenderResult with paths to generated matrix row and lawyer view artifacts.
    Side effects:
        Writes render artifacts under data/matrix and data/reports.
    """

    raise NotImplementedError("TODO(Claude): render cell outputs")


def assemble_matrix(cell_paths: list[str | Path]) -> Path:
    """TODO(Claude): assemble individual cell JSON files into the matrix output.

    Inputs:
        cell_paths: Paths to enriched Cell JSON files.
    Outputs:
        Path to the assembled matrix artifact.
    Side effects:
        Writes the assembled matrix under data/matrix.
    """

    raise NotImplementedError("TODO(Claude): assemble corpus matrix from cell JSON files")

