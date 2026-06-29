"""Run the pipeline over the full manifest with bounded concurrency and retry."""

from __future__ import annotations

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import time

from orchestrator.run_doc import process
from reg.config import PROJECT_ROOT, load_settings
from reg.logging_setup import configure_logging
from reg.render import assemble_matrix
from reg.schema import Manifest


STAGE_ORDER = ("ingest", "analyze", "verify", "enrich", "render")


def read_manifest(manifest_path: Path) -> list[Manifest]:
    """Read active manifest rows, skipping blank and commented lines."""

    lines = [
        line
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        return []

    reader = csv.DictReader(lines)
    return [Manifest.model_validate(row) for row in reader]


def dry_run(docs: list[Manifest]) -> None:
    """Validate and print the planned document stage order."""

    print("dry-run: no model or domain stages will be called")
    print(f"stage_order: {' -> '.join(STAGE_ORDER)}")

    if not docs:
        print("documents: 0 active rows in manifest.csv")
        return

    root = PROJECT_ROOT
    for doc in docs:
        source = Path(doc.path)
        if not source.is_absolute():
            source = root / source
        print(
            "document: "
            f"doc_id={doc.doc_id} source={source} jurisdiction={doc.jurisdiction} "
            f"type={doc.source_type} language={doc.language}"
        )


def _process_with_retry(doc: Manifest, max_retries: int) -> tuple[str, bool, str | None]:
    for attempt in range(1, max_retries + 1):
        try:
            process(doc)
            return doc.doc_id, True, None
        except Exception as exc:
            if attempt >= max_retries:
                return doc.doc_id, False, str(exc)
            time.sleep(min(2**attempt, 30))
    return doc.doc_id, False, "unreachable retry state"


def run_all(docs: list[Manifest]) -> int:
    """Process manifest documents and assemble the matrix for successful cells."""

    settings = load_settings()
    configure_logging()
    if not docs:
        print("No active documents in manifest.csv; skipping processing and matrix assembly.")
        return 0

    results: list[tuple[str, bool, str | None]] = []
    with ThreadPoolExecutor(max_workers=settings.concurrency) as executor:
        futures = {
            executor.submit(_process_with_retry, doc, settings.max_retries): doc
            for doc in docs
        }
        for future in as_completed(futures):
            results.append(future.result())

    successes = [doc_id for doc_id, ok, _error in results if ok]
    failures = [(doc_id, error) for doc_id, ok, error in results if not ok]

    for doc_id, error in failures:
        print(f"failed: doc_id={doc_id} error={error}")

    if successes:
        cell_paths = [settings.cells_dir / f"{doc_id}.json" for doc_id in successes]
        assemble_matrix(cell_paths)

    return 1 if failures else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the pipeline over manifest.csv.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned work only.")
    parser.add_argument(
        "--manifest",
        default=str(PROJECT_ROOT / "manifest.csv"),
        help="Path to manifest.csv",
    )
    args = parser.parse_args()

    docs = read_manifest(Path(args.manifest))
    if args.dry_run:
        dry_run(docs)
        return

    raise SystemExit(run_all(docs))


if __name__ == "__main__":
    main()

