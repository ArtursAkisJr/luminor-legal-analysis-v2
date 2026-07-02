"""Rendering stage: Cell -> Excel matrix row + lawyer verification view."""

from __future__ import annotations

import json
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from reg.config import settings
from reg.schema import Cell, FIELD_DISPLAY_NAMES, FIELD_NAMES, RenderResult


# Column layout matching the demo Excel:
# A-D: Regulation metadata
# E-O: Manufacturing (11 fields)
# P-Z: Retail & Wholesale (11 fields)
# AA-AK: Agriculture (11 fields)

_REG_COLS = ["Regulation ID", "Title", "Jurisdiction", "Consolidated"]
_SECTOR_NAMES = ["MANUFACTURING", "RETAIL & WHOLESALE", "AGRICULTURE"]
_SECTOR_KEYS = ["manufacturing", "retail_wholesale", "agriculture"]


def _field_value_to_string(field) -> str:
    """Convert a field value to a display string."""
    if isinstance(field.value, list):
        return "; ".join(str(v) for v in field.value)
    return str(field.value) if field.value else ""


def _create_workbook_with_headers() -> openpyxl.Workbook:
    """Create a new workbook with the matrix headers."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Matrix"

    # Styles
    header_font = Font(bold=True, size=11)
    sector_font = Font(bold=True, size=12, color="FFFFFF")
    sector_fills = [
        PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid"),  # Manufacturing
        PatternFill(start_color="548235", end_color="548235", fill_type="solid"),  # Retail
        PatternFill(start_color="BF8F00", end_color="BF8F00", fill_type="solid"),  # Agriculture
    ]
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    wrap_alignment = Alignment(wrap_text=True, vertical="top")

    # Row 1: Sector group headers
    ws.cell(row=1, column=1, value="REGULATION").font = header_font
    for i, (sector_name, fill) in enumerate(zip(_SECTOR_NAMES, sector_fills)):
        start_col = 5 + i * len(FIELD_NAMES)  # E=5, P=16, AA=27
        cell = ws.cell(row=1, column=start_col, value=sector_name)
        cell.font = sector_font
        cell.fill = fill
        # Merge across the field columns
        end_col = start_col + len(FIELD_NAMES) - 1
        ws.merge_cells(
            start_row=1, start_column=start_col,
            end_row=1, end_column=end_col,
        )

    # Row 2: Column headers
    for j, col_name in enumerate(_REG_COLS):
        cell = ws.cell(row=2, column=j + 1, value=col_name)
        cell.font = header_font
        cell.border = thin_border

    for i in range(3):  # 3 sectors
        start_col = 5 + i * len(FIELD_NAMES)
        for j, field_name in enumerate(FIELD_NAMES):
            display_name = FIELD_DISPLAY_NAMES.get(field_name, field_name)
            cell = ws.cell(row=2, column=start_col + j, value=display_name)
            cell.font = header_font
            cell.border = thin_border
            cell.alignment = wrap_alignment

    # Set column widths
    for col_idx in range(1, 5):
        ws.column_dimensions[get_column_letter(col_idx)].width = 18
    total_field_cols = 5 + 3 * len(FIELD_NAMES)
    for col_idx in range(5, total_field_cols + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 30

    # Freeze header rows
    ws.freeze_panes = "E3"

    return wb


def _add_cell_row(ws, row_num: int, cell: Cell) -> None:
    """Add one Cell as a row to the matrix worksheet."""
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    wrap_alignment = Alignment(wrap_text=True, vertical="top")

    # Regulation metadata (columns A-D)
    reg = cell.regulation
    ws.cell(row=row_num, column=1, value=reg.id).border = thin_border
    ws.cell(row=row_num, column=2, value=reg.title).border = thin_border
    ws.cell(row=row_num, column=3, value=reg.jurisdiction).border = thin_border
    ws.cell(row=row_num, column=4, value=reg.consolidated_version or "").border = thin_border

    # Sector fields
    sector_blocks = [
        cell.sectors.manufacturing,
        cell.sectors.retail_wholesale,
        cell.sectors.agriculture,
    ]

    for i, sector in enumerate(sector_blocks):
        start_col = 5 + i * len(FIELD_NAMES)
        for j, field_name in enumerate(FIELD_NAMES):
            # key_articles is a dedicated SectorBlock attribute, not a fields entry.
            if field_name == "key_articles":
                value = "; ".join(sector.key_articles)
            else:
                field = sector.fields.get(field_name)
                value = _field_value_to_string(field) if field else ""
            c = ws.cell(row=row_num, column=start_col + j, value=value)
            c.border = thin_border
            c.alignment = wrap_alignment


def _add_how_to_read_sheet(wb: openpyxl.Workbook) -> None:
    """Add the 'How to read this' explanatory sheet."""
    ws = wb.create_sheet("How to read this")
    explanations = [
        "How to read this matrix",
        "",
        "One row = one regulation. Three column groups = the three sectors. Under each sector, "
        "the same fixed question battery, plus a 'Key articles' reference column.",
        "",
        "Method: the full law is read in context (not chunked). All three sectors are extracted "
        "from a single read, which is why cross-sector findings appear in the discovery column.",
        "",
        "'Effect on energy decisions' flags DIRECT vs INDIRECT. This is the first-order routing "
        "question: does the regulation impose duties on this sector, or does it affect the sector "
        "through cost/price pass-throughs from other regulated parties?",
        "",
        "'Other material (discovery)' holds findings nobody asked for but that matter — e.g., "
        "blend mandates as indirect costs, or biomethane provisions as agricultural opportunities.",
        "",
        "Some answers point to a secondary instrument (e.g., Fund eligibility in a separate statute). "
        "These are flagged as cross-references, not auto-answered.",
        "",
        "STATUS: DRAFT generated from a single source document. Every cell is for analyst "
        "verification against the consolidated text before it feeds the Luminor report.",
    ]
    for i, text in enumerate(explanations, 1):
        ws.cell(row=i, column=1, value=text)
    ws.column_dimensions["A"].width = 120


def render_cell(cell: Cell) -> RenderResult:
    """Write the matrix row and lawyer verification view for one Cell.

    Inputs:
        cell: Verified or enriched Cell for one document.
    Outputs:
        RenderResult with paths to generated matrix row and lawyer view artifacts.
    Side effects:
        Writes render artifacts under data/matrix and data/reports.
    """
    # Ensure output directories exist
    settings.matrix_dir.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)

    # Write individual cell matrix (single-row workbook)
    row_path = settings.matrix_dir / f"{cell.cell_id}_row.xlsx"
    wb = _create_workbook_with_headers()
    ws = wb["Matrix"]
    _add_cell_row(ws, 3, cell)
    _add_how_to_read_sheet(wb)
    wb.save(str(row_path))

    # Write lawyer verification view (JSON with article references and verification status)
    lawyer_view = _build_lawyer_view(cell)
    lawyer_path = settings.reports_dir / f"{cell.cell_id}_lawyer_view.json"
    lawyer_path.write_text(
        json.dumps(lawyer_view, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return RenderResult(
        doc_id=cell.cell_id,
        matrix_row_path=str(row_path),
        lawyer_view_path=str(lawyer_path),
    )


def _build_lawyer_view(cell: Cell) -> dict:
    """Build the lawyer verification view: claim + article ref + status for each field."""
    view = {
        "cell_id": cell.cell_id,
        "regulation": cell.regulation.model_dump(),
        "provenance": {
            "phase": cell.provenance.phase,
            "analyze_model": cell.provenance.analyze_model,
            "generated_at": cell.provenance.generated_at.isoformat(),
        },
        "thresholds": [t.model_dump() for t in cell.thresholds],
        "penalties": [p.model_dump() for p in cell.penalties],
        "sectors": {},
    }

    sector_map = {
        "manufacturing": cell.sectors.manufacturing,
        "retail_wholesale": cell.sectors.retail_wholesale,
        "agriculture": cell.sectors.agriculture,
    }

    for sector_name, sector in sector_map.items():
        sector_view = {}
        for field_name, field in sector.fields.items():
            sector_view[field_name] = {
                "claim": field.value if isinstance(field.value, str) else str(field.value),
                "status": field.status,
                "sources": [
                    {
                        "article": s.article,
                        "snippet": s.snippet,
                    }
                    for s in field.sources
                ],
            }
        view["sectors"][sector_name] = sector_view

    return view


def assemble_matrix(cell_paths: list[str | Path]) -> Path:
    """Assemble individual cell JSON files into the full matrix Excel.

    Inputs:
        cell_paths: Paths to Cell JSON files.
    Outputs:
        Path to the assembled matrix workbook.
    Side effects:
        Writes the assembled matrix under data/matrix.
    """
    settings.matrix_dir.mkdir(parents=True, exist_ok=True)

    wb = _create_workbook_with_headers()
    ws = wb["Matrix"]

    row_num = 3  # Data starts at row 3
    for cell_path in cell_paths:
        path = Path(cell_path)
        if not path.exists():
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        cell = Cell.model_validate(raw)
        _add_cell_row(ws, row_num, cell)
        row_num += 1

    _add_how_to_read_sheet(wb)

    output_path = settings.matrix_dir / "regulation_matrix.xlsx"
    wb.save(str(output_path))
    return output_path
