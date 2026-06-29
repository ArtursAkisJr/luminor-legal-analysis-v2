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


def process(doc: Manifest) -> Cell:
    """Process one document through ingest, analyze, verify, enrich, and render."""

    logger = get_document_logger(doc.doc_id)

    try:
        logger.info("stage_start stage=ingest")
        ingest_result = ingest_document(doc)
        logger.info("stage_done stage=ingest")

        logger.info("stage_start stage=analyze")
        cell = analyze_document(ingest_result.markdown_path, doc)
        logger.info("stage_done stage=analyze")

        logger.info("stage_start stage=verify")
        cell = verify_cell(cell, ingest_result.index_path)
        _write_cell(cell)
        logger.info("stage_done stage=verify")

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
    parser.add_argument(
        "--manifest",
        default=str(PROJECT_ROOT / "manifest.csv"),
        help="Path to manifest.csv",
    )
    args = parser.parse_args()

    doc = load_manifest_doc(args.doc_id, Path(args.manifest))
    process(doc)


if __name__ == "__main__":
    main()

