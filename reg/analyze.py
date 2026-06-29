"""Full-document analysis stage: send whole law to Claude, get structured Cell back."""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

import anthropic

from reg.config import PROJECT_ROOT, settings
from reg.schema import (
    Cell,
    CrossReference,
    Field,
    Manifest,
    Provenance,
    Regulation,
    SectorBlock,
    Sectors,
    Source,
)


def _load_prompt() -> str:
    """Load the analyze prompt template."""
    prompt_path = PROJECT_ROOT / "prompts" / "analyze.md"
    return prompt_path.read_text(encoding="utf-8")


def _parse_response_to_cell(raw_json: dict, doc: Manifest) -> Cell:
    """Convert the model's JSON response into a validated Cell."""
    reg_data = raw_json["regulation"]

    def _parse_source(s: dict) -> Source:
        return Source(
            doc_id=s.get("doc_id", doc.doc_id),
            article=s.get("article", ""),
            char_start=s.get("char_start"),
            char_end=s.get("char_end"),
            snippet=s.get("snippet", ""),
        )

    def _parse_field(f) -> Field:
        # Handle model returning unexpected formats
        if isinstance(f, str):
            return Field(value=f, sources=[], status="supported", authored_by="model")
        if isinstance(f, list):
            return Field(value=", ".join(str(x) for x in f), sources=[], status="supported", authored_by="model")
        if not isinstance(f, dict):
            return Field(value=str(f), sources=[], status="supported", authored_by="model")

        sources = [_parse_source(s) for s in f.get("sources", [])]
        status = f.get("status", "supported")
        value = f.get("value", "")

        # If value is empty and status is not explicitly set, mark as not_addressed
        if not value and status == "supported":
            status = "not_addressed"

        return Field(
            value=value,
            sources=sources,
            status=status,
            authored_by="model",
        )

    def _parse_sector(sector_data: dict) -> SectorBlock:
        fields = {}
        raw_fields = sector_data.get("fields", {})
        # Model sometimes nests key_articles inside fields — extract it
        key_articles = sector_data.get("key_articles", raw_fields.pop("key_articles", []))
        if isinstance(key_articles, dict):
            # If model wrapped key_articles as a Field-like object, extract the value
            key_articles = key_articles.get("value", [])
            if isinstance(key_articles, str):
                key_articles = [a.strip() for a in key_articles.split(",")]
        for field_name, field_data in raw_fields.items():
            fields[field_name] = _parse_field(field_data)
        return SectorBlock(fields=fields, key_articles=key_articles)

    sectors_data = raw_json["sectors"]

    return Cell(
        cell_id=doc.doc_id,
        regulation=Regulation(
            id=reg_data.get("id", doc.doc_id),
            title=reg_data.get("title", doc.title),
            jurisdiction=reg_data.get("jurisdiction", doc.jurisdiction),
            instrument_type=reg_data.get("instrument_type", "law"),
            status=reg_data.get("status", "in_force"),
            consolidated_version=reg_data.get("consolidated_version"),
            source_doc_ids=reg_data.get("source_doc_ids", [doc.doc_id]),
        ),
        sectors=Sectors(
            manufacturing=_parse_sector(sectors_data.get("manufacturing", {})),
            retail_wholesale=_parse_sector(sectors_data.get("retail_wholesale", {})),
            agriculture=_parse_sector(sectors_data.get("agriculture", {})),
        ),
        cross_references=[
            CrossReference(instrument=cr["instrument"], note=cr["note"])
            for cr in raw_json.get("cross_references", [])
        ],
        provenance=Provenance(
            analyze_model=settings.analyze_model,
            verify_model=settings.verify_model,
            generated_at=datetime.now(UTC),
            phase="draft",
        ),
    )


def analyze_document(markdown_path: str, doc: Manifest) -> Cell:
    """Send the full document to Claude for structured analysis.

    Inputs:
        markdown_path: Path to the full markdown document produced by ingest.
        doc: Manifest row describing the source document and metadata.
    Outputs:
        Draft Cell covering all sectors with every claim cited.
    Side effects:
        Calls the Claude API with the full document in context.
    """
    # Load the full markdown
    md_text = Path(markdown_path).read_text(encoding="utf-8")

    # Load the analysis prompt
    prompt_template = _load_prompt()

    # Build the user message
    user_message = (
        f"{prompt_template}\n\n"
        f"---\n\n"
        f"## Document Metadata\n"
        f"- **Document ID**: {doc.doc_id}\n"
        f"- **Title**: {doc.title}\n"
        f"- **Jurisdiction**: {doc.jurisdiction}\n"
        f"- **Language**: {doc.language}\n\n"
        f"## Full Document Text\n\n"
        f"{md_text}"
    )

    # Call Claude API with streaming (required for large max_tokens)
    # Retry with exponential backoff for rate limits (large docs exceed 10K tokens/min)
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        max_retries=0,  # We handle retries ourselves for better backoff
    )
    log = logging.getLogger(__name__)

    collected_text = []
    stop_reason = None

    max_attempts = 8
    for attempt in range(1, max_attempts + 1):
        try:
            collected_text = []
            with client.messages.stream(
                model=settings.analyze_model,
                max_tokens=32000,
                messages=[
                    {
                        "role": "user",
                        "content": user_message,
                    }
                ],
                system=(
                    "You are a legal analysis expert. Respond ONLY with a valid JSON object. "
                    "No markdown code fences, no explanatory text before or after the JSON. "
                    "The JSON must match the schema specified in the prompt exactly. "
                    "Keep field values concise but complete — aim for 1-3 sentences per field."
                ),
            ) as stream:
                for text in stream.text_stream:
                    collected_text.append(text)
                final_message = stream.get_final_message()
                stop_reason = final_message.stop_reason
            break  # success
        except anthropic.RateLimitError:
            if attempt == max_attempts:
                raise
            wait = min(30 * attempt, 120)  # 30s, 60s, 90s, 120s, ...
            log.warning("rate limited, waiting %ds before retry %d/%d", wait, attempt, max_attempts)
            time.sleep(wait)

    # Extract the JSON from the response
    response_text = "".join(collected_text).strip()

    # Strip markdown code fences if present
    if response_text.startswith("```"):
        lines = response_text.split("\n")
        # Remove first line (```json) and last line (```)
        lines = [l for l in lines[1:] if l.strip() != "```"]
        response_text = "\n".join(lines)

    # Parse JSON — try direct first, then repair
    try:
        raw_json = json.loads(response_text)
    except json.JSONDecodeError:
        if stop_reason == "end_turn":
            # Complete response but malformed JSON — try fixing common issues
            raw_json = _fix_malformed_json(response_text)
        else:
            # Truncated response — try closing open structures
            raw_json = _repair_truncated_json(response_text)

    return _parse_response_to_cell(raw_json, doc)


def _fix_malformed_json(text: str) -> dict:
    """Fix common JSON issues: unescaped quotes, control chars in strings."""
    import re as _re

    # Fix unescaped control characters inside string values
    def _clean_string_content(m: _re.Match) -> str:
        s = m.group(0)
        # Escape unescaped control chars
        s = s.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
        return s

    # Try fixing unescaped newlines/tabs inside JSON strings
    fixed = _re.sub(r'"(?:[^"\\]|\\.)*"', _clean_string_content, text)
    try:
        return json.loads(fixed)
    except json.JSONDecodeError:
        pass

    # Try truncating at the error point and repairing
    return _repair_truncated_json(text)


def _repair_truncated_json(text: str) -> dict:
    """Attempt to repair truncated JSON by closing open structures."""
    # First try parsing as-is
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Find the last successfully closed structure
    # Try progressively adding closing characters
    for suffix in ['"}]}}}}', '"]}}}}}', '"}}}}}', '"]}}}', '"}}}', '"}}', '"}']:
        try:
            return json.loads(text + suffix)
        except json.JSONDecodeError:
            continue

    # Last resort: truncate to last complete key-value and close
    # Find the last complete "key": "value" or "key": [...]
    last_comma = text.rfind(",")
    if last_comma > 0:
        truncated = text[:last_comma]
        for suffix in ['}}}}}', '}}}}', '}}}', '}}', '}']:
            try:
                return json.loads(truncated + suffix)
            except json.JSONDecodeError:
                continue

    raise ValueError(
        f"Could not repair truncated JSON (length={len(text)}, "
        f"stop_reason was not end_turn). First 200 chars: {text[:200]}"
    )
