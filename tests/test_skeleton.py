from __future__ import annotations

from datetime import UTC, datetime
import unittest

from pydantic import ValidationError

from reg.analyze import analyze_document
from reg.config import PROJECT_ROOT, load_settings
from reg.corpus import enrich_cell, index_document, search
from reg.ingest import ingest_document
from reg.render import assemble_matrix, render_cell
from reg.schema import (
    Cell,
    Field,
    Manifest,
    Provenance,
    Regulation,
    SectorBlock,
    Sectors,
    Source,
)
from reg.verify import verify_cell


def sample_manifest() -> Manifest:
    return Manifest(
        doc_id="example-eu",
        path="data/raw/example.pdf",
        jurisdiction="EU",
        source_type="pdf",
        language="en",
        title="Example regulation",
    )


def sample_cell() -> Cell:
    empty_field = Field(
        value="",
        sources=[],
        status="not_addressed",
        authored_by="model",
    )
    sector = SectorBlock(fields={"placeholder": empty_field}, key_articles=[])
    return Cell(
        cell_id="example-eu",
        regulation=Regulation(
            id="example-eu",
            title="Example regulation",
            jurisdiction="EU",
            instrument_type="regulation",
            status="unknown",
            consolidated_version=None,
            source_doc_ids=["example-eu"],
        ),
        sectors=Sectors(
            manufacturing=sector,
            retail_wholesale=sector,
            agriculture=sector,
        ),
        cross_references=[],
        provenance=Provenance(
            analyze_model="placeholder-analyze-model-confirm-id",
            verify_model="placeholder-verify-model-confirm-id",
            generated_at=datetime.now(UTC),
            phase="draft",
        ),
    )


class SkeletonTests(unittest.TestCase):
    def test_config_loads_from_env_example(self) -> None:
        settings = load_settings(PROJECT_ROOT / ".env.example")

        self.assertEqual(settings.concurrency, 1)
        self.assertEqual(settings.max_retries, 3)
        self.assertEqual(settings.embedding_dimensions, 1536)
        self.assertTrue(settings.prompt_cache)

    def test_stubs_raise_not_implemented(self) -> None:
        doc = sample_manifest()
        cell = sample_cell()

        stub_calls = [
            lambda: ingest_document(doc),
            lambda: analyze_document("data/markdown/example.md", doc),
            lambda: verify_cell(cell, "index/example-eu.json"),
            lambda: index_document(doc, "data/markdown/example.md"),
            lambda: enrich_cell(cell),
            lambda: search("query"),
            lambda: render_cell(cell),
            lambda: assemble_matrix([]),
        ]

        for call in stub_calls:
            with self.subTest(call=call):
                with self.assertRaisesRegex(NotImplementedError, "TODO\\(Claude\\)"):
                    call()

    def test_field_with_value_requires_source_unless_not_addressed(self) -> None:
        with self.assertRaises(ValidationError):
            Field(
                value="A supported claim.",
                sources=[],
                status="supported",
                authored_by="model",
            )

        field = Field(
            value="A supported claim.",
            sources=[
                Source(
                    doc_id="example-eu",
                    article="Art 1",
                    char_start=None,
                    char_end=None,
                    snippet="Art 1 locator",
                )
            ],
            status="supported",
            authored_by="model",
        )
        self.assertEqual(field.status, "supported")

    def test_not_addressed_accepts_empty_source(self) -> None:
        field = Field(
            value="",
            sources=[],
            status="not_addressed",
            authored_by="model",
        )
        self.assertEqual(field.status, "not_addressed")


if __name__ == "__main__":
    unittest.main()

