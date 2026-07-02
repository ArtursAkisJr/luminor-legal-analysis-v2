"""Consolidation stage: unite all per-document cells into corpus-wide views.

This stage runs once, after every document has been analyzed. It reads all cell
JSON files together and produces cross-document artifacts.

Two layers:
  1. Deterministic (this module, no API cost): the gap register and the
     corpus-wide quantitative register. These are pure re-shapes of the facts
     already in the cells.
  2. Interpretation (added later, one LLM pass over all cells): materiality
     ranking, the unified deadline calendar, and terminology harmonization.
     The interpretation layer is where per-document facts become a prioritized,
     bank-facing view — deliberately kept out of the per-document analyze stage.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import anthropic
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from reg.config import PROJECT_ROOT, settings
from reg.schema import Cell, FIELD_DISPLAY_NAMES

log = logging.getLogger(__name__)

_SECTOR_LABELS = {
    "manufacturing": "Manufacturing",
    "retail_wholesale": "Retail & Wholesale",
    "agriculture": "Agriculture",
}


def load_all_cells(cells_dir: Path | None = None) -> list[Cell]:
    """Load and validate every cell JSON in the cells directory."""
    cells_dir = cells_dir or settings.cells_dir
    cells: list[Cell] = []
    for path in sorted(cells_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        cells.append(Cell.model_validate(raw))
    return cells


def build_gap_register(cells: list[Cell]) -> list[dict]:
    """Every unanswered field and every cross-reference pointer across the corpus.

    Turns silent blanks into an explicit follow-up list: fields the regulation
    did not address, plus pointers to secondary instruments that must be read
    separately (they are flagged, never auto-answered).
    """
    rows: list[dict] = []
    for cell in cells:
        reg = cell.regulation
        sector_map = {
            "manufacturing": cell.sectors.manufacturing,
            "retail_wholesale": cell.sectors.retail_wholesale,
            "agriculture": cell.sectors.agriculture,
        }
        for sector_key, sector in sector_map.items():
            for field_name, field in sector.fields.items():
                if field.status == "not_addressed":
                    rows.append(
                        {
                            "regulation_id": reg.id,
                            "title": reg.title,
                            "jurisdiction": reg.jurisdiction,
                            "sector": _SECTOR_LABELS.get(sector_key, sector_key),
                            "type": "not_addressed",
                            "field": FIELD_DISPLAY_NAMES.get(field_name, field_name),
                            "note": field.value if isinstance(field.value, str) else "",
                        }
                    )
        for cr in cell.cross_references:
            rows.append(
                {
                    "regulation_id": reg.id,
                    "title": reg.title,
                    "jurisdiction": reg.jurisdiction,
                    "sector": "(all)",
                    "type": "cross_reference",
                    "field": cr.instrument,
                    "note": cr.note,
                }
            )
    return rows


def build_quantitative_register(cells: list[Cell]) -> list[dict]:
    """Flatten every threshold and penalty across the corpus into one table.

    Each quantity is tagged with its regulation so the register stays filterable
    as the corpus grows to 40+ documents.
    """
    rows: list[dict] = []
    for cell in cells:
        reg = cell.regulation
        for t in cell.thresholds:
            rows.append(
                {
                    "regulation_id": reg.id,
                    "jurisdiction": reg.jurisdiction,
                    "kind": "threshold",
                    "description": t.description,
                    "value": t.value,
                    "unit": t.unit,
                    "applies_to": t.applies_to,
                    "article": t.article,
                }
            )
        for p in cell.penalties:
            rows.append(
                {
                    "regulation_id": reg.id,
                    "jurisdiction": reg.jurisdiction,
                    "kind": "penalty",
                    "description": p.description,
                    "value": p.amount,
                    "unit": "",
                    "applies_to": p.trigger,
                    "article": p.article,
                }
            )
    return rows


def _deadline_digest(cells: list[Cell]) -> str:
    """Compact text of each regulation's dated provisions, for the LLM extractor.

    Feeds only the fields that can carry a date (each sector's timeline notes,
    plus thresholds and penalties) — keeps the prompt small as the corpus grows.
    """
    blocks: list[str] = []
    for cell in cells:
        reg = cell.regulation
        lines = [f"== Regulation: {reg.id} | {reg.title} | {reg.jurisdiction} =="]
        sector_map = {
            "Manufacturing": cell.sectors.manufacturing,
            "Retail & Wholesale": cell.sectors.retail_wholesale,
            "Agriculture": cell.sectors.agriculture,
        }
        for label, sector in sector_map.items():
            field = sector.fields.get("deadline_timeline")
            if field and isinstance(field.value, str) and field.value.strip():
                lines.append(f"deadline_timeline ({label}): {field.value}")
        if cell.thresholds:
            lines.append("Thresholds:")
            for t in cell.thresholds:
                lines.append(
                    f"  - {t.value} | {t.description} | applies_to: {t.applies_to} | {t.article}"
                )
        if cell.penalties:
            lines.append("Penalties:")
            for p in cell.penalties:
                lines.append(f"  - {p.amount} | {p.description} | {p.article}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def extract_deadline_calendar(cells: list[Cell]) -> list[dict]:
    """One LLM pass over all cells: pull dated obligations into a sorted calendar.

    Returns an empty list (and logs) on any failure, so the deterministic
    artifacts are never blocked by the interpretation layer.
    """
    if not cells:
        return []

    prompt_path = PROJECT_ROOT / "prompts" / "deadline_calendar.md"
    prompt = prompt_path.read_text(encoding="utf-8")
    digest = _deadline_digest(cells)

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=2)
    try:
        with client.messages.stream(
            model=settings.analyze_model,
            max_tokens=32000,
            system=[{"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": digest}],
        ) as stream:
            text = "".join(stream.text_stream).strip()
            stop_reason = stream.get_final_message().stop_reason
    except Exception:
        log.exception("deadline calendar extraction failed; leaving calendar empty")
        return []

    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(l for l in lines[1:] if l.strip() != "```")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log.warning("deadline calendar JSON unparseable (stop_reason=%s); leaving empty", stop_reason)
        return []

    calendar = data.get("deadline_calendar", []) if isinstance(data, dict) else []
    calendar = [c for c in calendar if isinstance(c, dict)]
    calendar.sort(key=lambda c: str(c.get("date_iso", "")))
    return calendar


def _write_sheet(ws, headers: list[str], rows: list[dict], keys: list[str]) -> None:
    """Write a styled header row plus data rows to a worksheet."""
    header_font = Font(bold=True, size=11)
    header_fill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
    header_font_white = Font(bold=True, size=11, color="FFFFFF")
    wrap = Alignment(wrap_text=True, vertical="top")

    for col, header in enumerate(headers, start=1):
        c = ws.cell(row=1, column=col, value=header)
        c.font = header_font_white
        c.fill = header_fill

    for r, row in enumerate(rows, start=2):
        for col, key in enumerate(keys, start=1):
            c = ws.cell(row=r, column=col, value=row.get(key, ""))
            c.alignment = wrap

    # Reasonable widths
    for col in range(1, len(headers) + 1):
        letter = openpyxl.utils.get_column_letter(col)
        ws.column_dimensions[letter].width = 24
    ws.freeze_panes = "A2"


def consolidate(cells_dir: Path | None = None, use_llm: bool = True) -> dict:
    """Build the consolidation artifacts and write them to disk.

    Inputs:
        cells_dir: directory of cell JSON files (defaults to configured dir).
        use_llm: if True, run the LLM deadline-calendar extraction; if False,
            skip it (deterministic artifacts only, no API cost).
    Outputs:
        A summary dict with the artifact paths and row counts.
    Side effects:
        Writes data/reports/consolidation.json and data/matrix/consolidation.xlsx.
    """
    cells = load_all_cells(cells_dir)

    gap_register = build_gap_register(cells)
    quantitative_register = build_quantitative_register(cells)
    deadline_calendar = extract_deadline_calendar(cells) if use_llm else []

    report = {
        "document_count": len(cells),
        "documents": [
            {
                "regulation_id": c.regulation.id,
                "title": c.regulation.title,
                "jurisdiction": c.regulation.jurisdiction,
                "thresholds": len(c.thresholds),
                "penalties": len(c.penalties),
            }
            for c in cells
        ],
        "gap_register": gap_register,
        "quantitative_register": quantitative_register,
        "deadline_calendar": deadline_calendar,
        # Materiality is assigned by a human analyst (see the blank column on the
        # Quantitative register sheet) — deliberately not auto-generated.
        "materiality": [],
    }

    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    settings.matrix_dir.mkdir(parents=True, exist_ok=True)

    json_path = settings.reports_dir / "consolidation.json"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    wb = openpyxl.Workbook()
    ws_gap = wb.active
    ws_gap.title = "Gap register"
    _write_sheet(
        ws_gap,
        ["Regulation", "Title", "Jurisdiction", "Sector", "Type", "Field / instrument", "Note"],
        gap_register,
        ["regulation_id", "title", "jurisdiction", "sector", "type", "field", "note"],
    )

    ws_q = wb.create_sheet("Quantitative register")
    _write_sheet(
        ws_q,
        ["Regulation", "Jurisdiction", "Kind", "Description", "Value / amount", "Unit",
         "Applies to / trigger", "Article", "Materiality (analyst)"],
        quantitative_register,
        ["regulation_id", "jurisdiction", "kind", "description", "value", "unit",
         "applies_to", "article", "materiality"],
    )

    ws_cal = wb.create_sheet("Deadline calendar")
    _write_sheet(
        ws_cal,
        ["Date", "Date (as written)", "Obligation", "Applies to", "Regulation", "Article"],
        deadline_calendar,
        ["date_iso", "date_raw", "obligation", "applies_to", "regulation_id", "article"],
    )

    xlsx_path = settings.matrix_dir / "consolidation.xlsx"
    wb.save(str(xlsx_path))

    return {
        "consolidation_json": str(json_path),
        "consolidation_xlsx": str(xlsx_path),
        "document_count": len(cells),
        "gap_rows": len(gap_register),
        "quantitative_rows": len(quantitative_register),
        "deadline_rows": len(deadline_calendar),
    }
