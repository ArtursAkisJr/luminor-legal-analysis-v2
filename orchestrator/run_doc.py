"""Run the pipeline for a single document."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from reg.analyze import analyze_document
from reg.config import PROJECT_ROOT, load_settings
from reg.corpus import enrich_cell
from reg.ingest import ingest_document
from reg.logging_setup import get_document_logger
from reg.render import render_cell
from reg.schema import Cell, Manifest, write_model_json
from reg.verify import verify_cell


def _manifest_rows(manifest_path: Path) -> list[Manifest]:
    lines = [
        line
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        return []

    reader = csv.DictReader(lines)
    return [Manifest.model_validate(row) for row in reader]


def load_manifest_doc(doc_id: str, manifest_path: Path | None = None) -> Manifest:
    """Load one manifest row by document id."""

    manifest_path = manifest_path or PROJECT_ROOT / "manifest.csv"
    for doc in _manifest_rows(manifest_path):
        if doc.doc_id == doc_id:
            return doc
    raise KeyError(f"Document id not found in manifest: {doc_id}")


def _write_cell(cell: Cell) -> Path:
    settings = load_settings()
    target = settings.cells_dir / f"{cell.cell_id}.json"
    write_model_json(cell, target)
    return target


def process(doc: Manifest, resume: bool = False) -> Cell:
    """Process one document through ingest, analyze, verify, enrich, and render.

    If resume=True, skip ingest+analyze if a draft cell already exists on disk.
    """

    logger = get_document_logger(doc.doc_id)
    s = load_settings()
    cell_path = s.cells_dir / f"{doc.doc_id}.json"
    cell: Cell | None = None
    index_path: str | None = None

    # Check for existing cell and index when resuming
    if resume and cell_path.exists():
        import json
        raw = json.loads(cell_path.read_text(encoding="utf-8"))
        cell = Cell.model_validate(raw)
        logger.info("resume: loaded existing cell (phase=%s)", cell.provenance.phase)

        # Check if index exists too
        idx_path = s.index_dir / f"{doc.doc_id}.json"
        if idx_path.exists():
            index_path = str(idx_path)

    try:
        if cell is None:
            logger.info("stage_start stage=ingest")
            ingest_result = ingest_document(doc)
            index_path = ingest_result.index_path
            logger.info("stage_done stage=ingest")

            logger.info("stage_start stage=analyze")
            cell = analyze_document(ingest_result.markdown_path, doc)
            _write_cell(cell)
            logger.info("stage_done stage=analyze")
        else:
            # Still need ingest for index if not found
            if index_path is None:
                logger.info("stage_start stage=ingest (for index)")
                ingest_result = ingest_document(doc)
                index_path = ingest_result.index_path
                logger.info("stage_done stage=ingest")

        if cell.provenance.phase == "draft":
            logger.info("stage_start stage=verify")
            cell = verify_cell(cell, index_path)
            _write_cell(cell)
            logger.info("stage_done stage=verify")

        if cell.provenance.phase == "verified":
            logger.info("stage_start stage=enrich")
            cell = enrich_cell(cell)
            _write_cell(cell)
            logger.info("stage_done stage=enrich")

        logger.info("stage_start stage=render")
        render_cell(cell)
        logger.info("stage_done stage=render")
        return cell
    except Exception:
        logger.exception("document_run_failed")
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the pipeline for one document.")
    parser.add_argument("--doc-id", required=True, help="Document id from manifest.csv")
    parser.add_argument("--resume", action="store_true", help="Resume from existing cell JSON")
    parser.add_argument(
        "--manifest",
        default=str(PROJECT_ROOT / "manifest.csv"),
        help="Path to manifest.csv",
    )
    args = parser.parse_args()

    doc = load_manifest_doc(args.doc_id, Path(args.manifest))
    process(doc, resume=args.resume)


if __name__ == "__main__":
    main()

