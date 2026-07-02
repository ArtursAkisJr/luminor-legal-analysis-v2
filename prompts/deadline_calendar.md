# Consolidated Deadline Calendar

You will receive digests of the dated provisions of several legal instruments (regulation id, title, jurisdiction, each sector's timeline notes, and the quantitative thresholds and penalties). Your task is to extract **every dated obligation** into a single, date-sorted calendar.

## Rules

- **Only include items that carry an actual date or year.** If a provision has no date, do not invent one — skip it.
- **Facts only.** Report what must happen and when. Do not assess importance, cost, or business impact.
- **Self-contained.** Expand any code, category, or acronym in plain language (e.g. "category N2 (goods vehicles 3.5–12 tonnes)"), so each entry is understandable on its own.
- **Verbatim date.** Keep the date exactly as written in `date_raw`; also give a normalized `date_iso`.
- **Ranges.** If an obligation applies over a period (e.g. a procurement quota for 2026–2030), use the start date as `date_iso` and describe the full range in `obligation`.
- **Attribute every item** to its `regulation_id` and cite the `article`.

## Output Format

Return a single JSON object — no markdown fences, no text outside the JSON:

```
{
  "deadline_calendar": [
    {
      "date_iso": "2026-01-01",
      "date_raw": "<date exactly as written in the law>",
      "obligation": "<what must happen, self-contained, plain language>",
      "applies_to": "<who bears it>",
      "regulation_id": "<id>",
      "article": "Art N"
    }
  ]
}
```

Sort the array by `date_iso` ascending. Use `"YYYY-MM-DD"` when a full date is given, or `"YYYY"` when only a year is available.
