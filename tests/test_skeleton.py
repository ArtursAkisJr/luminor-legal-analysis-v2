from __future__ import annotations

from datetime import UTC, datetime
import unittest

from pydantic import ValidationError

from reg.config import PROJECT_ROOT, load_settings
from reg.schema import (
    Cell,
    Field,
    FIELD_NAMES,
    Manifest,
    Provenance,
    Regulation,
    SectorBlock,
    Sectors,
    Source,
)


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

    def test_field_names_populated(self) -> None:
        self.assertGreater(len(FIELD_NAMES), 0)
        self.assertIn("effect_on_energy_decisions", FIELD_NAMES)
        self.assertIn("key_articles", FIELD_NAMES)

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

    def test_ingest_produces_markdown_and_index(self) -> None:
        """Test that ingest works on the sample docx."""
        from pathlib import Path
        sample_docx = PROJECT_ROOT / "data" / "raw" / "AR_2026-05-22.docx"
        if not sample_docx.exists():
            self.skipTest("Sample docx not available")

        from reg.ingest import ingest_document
        doc = Manifest(
            doc_id="test-lt-altfuel",
            path=str(sample_docx),
            jurisdiction="LT",
            source_type="docx",
            language="lt",
            title="Test Law",
        )
        result = ingest_document(doc)
        self.assertTrue(Path(result.markdown_path).exists())
        self.assertTrue(Path(result.index_path).exists())
        self.assertGreater(result.metadata["article_count"], 30)

        # Clean up test files
        Path(result.markdown_path).unlink(missing_ok=True)
        Path(result.index_path).unlink(missing_ok=True)

    def test_corpus_passthrough(self) -> None:
        """Test that corpus functions work as pass-through in MVP."""
        from reg.corpus import enrich_cell, index_document, search

        doc = sample_manifest()
        cell = sample_cell()

        # Should not raise
        index_document(doc, "data/markdown/example.md")
        enriched = enrich_cell(cell)
        self.assertEqual(enriched.provenance.phase, "enriched")
        results = search("test query")
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
