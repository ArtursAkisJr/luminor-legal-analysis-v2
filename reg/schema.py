"""Pydantic data contracts shared by the pipeline stages."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field as PydanticField, model_validator


FIELD_NAMES: list[str] = [
    "effect_on_energy_decisions",
    "applies_to_whom",
    "mandatory_requirements",
    "exceptions",
    "deadline_timeline",
    "taxes_and_costs",
    "non_compliance_cost",
    "state_support",
    "capex_opex",
    "other_material_discovery",
    "key_articles",
]

FIELD_DISPLAY_NAMES: dict[str, str] = {
    "effect_on_energy_decisions": "Effect on energy decisions (direct / indirect)",
    "applies_to_whom": "Applies to whom",
    "mandatory_requirements": "Mandatory requirements",
    "exceptions": "Exceptions",
    "deadline_timeline": "Deadline / timeline",
    "taxes_and_costs": "Taxes & costs",
    "non_compliance_cost": "Non-compliance cost",
    "state_support": "State support",
    "capex_opex": "CapEx / OpEx",
    "other_material_discovery": "Other material (discovery)",
    "key_articles": "Key articles",
}


Jurisdiction = Literal["EU", "EE", "LV", "LT"]
SourceType = Literal["docx", "pdf"]
FieldStatus = Literal["supported", "unsupported", "needs_human", "not_addressed"]
Author = Literal["model", "analyst"]
Phase = Literal["draft", "verified", "enriched"]


class Manifest(BaseModel):
    doc_id: str
    path: str
    jurisdiction: Jurisdiction
    source_type: SourceType
    language: str
    title: str


class ArticleIndexEntry(BaseModel):
    article: str
    text: str
    char_start: int
    char_end: int
    heading_path: list[str]
    page: int | None = None
    para_index: int | None = None


class Source(BaseModel):
    doc_id: str
    article: str
    char_start: int | None = None
    char_end: int | None = None
    snippet: str


class Field(BaseModel):
    value: str | list[Any]
    sources: list[Source] = PydanticField(default_factory=list)
    status: FieldStatus
    authored_by: Author

    @model_validator(mode="after")
    def require_source_for_addressed_value(self) -> "Field":
        has_value = bool(self.value) if isinstance(self.value, str) else len(self.value) > 0
        if has_value and self.status != "not_addressed" and not self.sources:
            raise ValueError(
                "A field with a non-empty value and status other than not_addressed "
                "must have at least one source."
            )
        return self


class SectorBlock(BaseModel):
    fields: dict[str, Field] = PydanticField(default_factory=dict)
    key_articles: list[str] = PydanticField(default_factory=list)


class Threshold(BaseModel):
    """A single quantitative limit, rate, ratio, share, or capacity in the law.

    Facts only — the verbatim number plus what it governs. No business interpretation.
    """

    description: str
    value: str
    unit: str = ""
    applies_to: str = ""
    article: str = ""


class Penalty(BaseModel):
    """A single fine, sanction, or penalty formula in the law.

    `amount` is copied verbatim, including any formula (e.g. "EUR 10,000 + MJ x 0.20").
    """

    description: str
    amount: str
    trigger: str = ""
    article: str = ""


class Regulation(BaseModel):
    id: str
    title: str
    jurisdiction: Jurisdiction
    instrument_type: str
    status: str
    consolidated_version: str | None = None
    source_doc_ids: list[str]


class Sectors(BaseModel):
    manufacturing: SectorBlock
    retail_wholesale: SectorBlock
    agriculture: SectorBlock


class CrossReference(BaseModel):
    instrument: str
    note: str


class Provenance(BaseModel):
    analyze_model: str
    verify_model: str
    generated_at: datetime
    phase: Phase


class Cell(BaseModel):
    cell_id: str
    regulation: Regulation
    sectors: Sectors
    thresholds: list[Threshold] = PydanticField(default_factory=list)
    penalties: list[Penalty] = PydanticField(default_factory=list)
    cross_references: list[CrossReference] = PydanticField(default_factory=list)
    provenance: Provenance


class IngestResult(BaseModel):
    doc_id: str
    markdown_path: str
    index_path: str
    metadata: dict[str, Any] = PydanticField(default_factory=dict)


class RenderResult(BaseModel):
    doc_id: str
    matrix_row_path: str | None = None
    lawyer_view_path: str | None = None
    metadata: dict[str, Any] = PydanticField(default_factory=dict)


def write_model_json(model: BaseModel, path: str | Path) -> None:
    """Write a pydantic model as indented JSON."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(model.model_dump_json(indent=2), encoding="utf-8")

