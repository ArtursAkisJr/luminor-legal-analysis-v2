# reg-render

Converts Cell JSON into two output formats: the Excel matrix and the lawyer verification view.

## Two Audiences, One Record

The same Cell record produces two views:

### Excel Matrix (analyst view)
- One row per regulation, three sector groups across the top
- 11 question battery fields under each sector
- The analyst uses this for cross-country comparison and to draft the Word report
- Assembled from individual cell JSONs by `assemble_matrix()`

### Lawyer Verification View (JSON)
- Leads with the legal claim, its article citation, and verification status
- Allows fast validation: claim → cited article → source text
- Written per document to `data/reports/{doc_id}_lawyer_view.json`

## Matrix Layout

| Cols A-D | Cols E-O | Cols P-Z | Cols AA-AK |
|----------|----------|----------|------------|
| Regulation metadata | Manufacturing | Retail & Wholesale | Agriculture |

## Assembly

Individual cells are written during `render_cell()`. The full matrix is assembled by `assemble_matrix()` after all documents complete, reading from `data/cells/*.json`.
