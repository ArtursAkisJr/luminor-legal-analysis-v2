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
    Penalty,
    Provenance,
    Regulation,
    SectorBlock,
    Sectors,
    Source,
    Threshold,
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

    def _parse_thresholds(items) -> list[Threshold]:
        if not isinstance(items, list):
            return []
        out = []
        for t in items:
            if not isinstance(t, dict):
                continue
            out.append(
                Threshold(
                    description=t.get("description", ""),
                    value=str(t.get("value", "")),
                    unit=t.get("unit", ""),
                    applies_to=t.get("applies_to", ""),
                    article=t.get("article", ""),
                )
            )
        return out

    def _parse_penalties(items) -> list[Penalty]:
        if not isinstance(items, list):
            return []
        out = []
        for p in items:
            if not isinstance(p, dict):
                continue
            out.append(
                Penalty(
                    description=p.get("description", ""),
                    amount=str(p.get("amount", "")),
                    trigger=p.get("trigger", ""),
                    article=p.get("article", ""),
                )
            )
        return out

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
        thresholds=_parse_thresholds(raw_json.get("thresholds", [])),
        penalties=_parse_penalties(raw_json.get("penalties", [])),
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

    # Static system prompt: the base instruction + the full analyze.md template.
    # This is byte-identical across every document, so we mark it cacheable —
    # once the corpus is large (or an LLM verify pass reuses the prefix within
    # the cache TTL) the instruction tokens stop being re-billed on every run.
    # The volatile per-document content stays in the user turn, after the
    # cache breakpoint, so it never invalidates the cached prefix.
    system_blocks = [
        {
            "type": "text",
            "text": (
                "You are a legal analysis expert. Respond ONLY with a valid JSON object. "
                "No markdown code fences, no explanatory text before or after the JSON. "
                "The JSON must match the schema specified below exactly. "
                "Be factual and self-contained: reproduce every number, code, and category "
                "verbatim and expand it in plain language. Never omit a required quantity or "
                "definition to keep a field short. State facts only — no business-impact "
                "interpretation.\n\n"
                f"{prompt_template}"
            ),
            "cache_control": {"type": "ephemeral"},
        }
    ]

    # Build the user message (volatile — the per-document content only).
    user_message = (
        f"## Document Metadata\n"
        f"- **Document ID**: {doc.doc_id}\n"
        f"- **Title**: {doc.title}\n"
        f"- **Jurisdiction**: {doc.jurisdiction}\n"
        f"- **Language**: {doc.language}\n\n"
        f"## Full Document Text\n\n"
        f"{md_text}"
    )

    # Call Claude API with streaming. The account's token rate limits are far
    # larger than any single document, so no throttling is needed; the only
    # failure mode worth retrying is a stream that ends incomplete
    # (stop_reason != "end_turn"), which yields truncated, unrepairable JSON.
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        max_retries=0,  # We handle retries ourselves for better backoff
    )
    log = logging.getLogger(__name__)

    response_text = ""
    stop_reason = None

    max_attempts = 5
    for attempt in range(1, max_attempts + 1):
        try:
            collected_text = []
            with client.messages.stream(
                model=settings.analyze_model,
                # Room for a large factual JSON (thresholds/penalties can run to
                # dozens of entries) plus adaptive thinking, which shares this
                # budget. Streaming avoids the SDK's non-streaming timeout guard.
                max_tokens=64000,
                # Let the model decide when to reason — this is the stage where
                # cross-article connections (a duty in one chapter, its penalty
                # in another) must be caught. Effort high, not xhigh: the task is
                # careful extraction, not open-ended agentic work.
                thinking={"type": "adaptive"},
                output_config={"effort": "high"},
                messages=[
                    {
                        "role": "user",
                        "content": user_message,
                    }
                ],
                system=system_blocks,
            ) as stream:
                for text in stream.text_stream:
                    collected_text.append(text)
                final_message = stream.get_final_message()
                stop_reason = final_message.stop_reason
        except anthropic.RateLimitError:
            if attempt == max_attempts:
                raise
            wait = min(30 * attempt, 120)  # 30s, 60s, 90s, 120s, ...
            log.warning("rate limited, waiting %ds before retry %d/%d", wait, attempt, max_attempts)
            time.sleep(wait)
            continue

        response_text = "".join(collected_text).strip()
        if stop_reason == "end_turn":
            break  # clean completion

        # Incomplete generation (truncated mid-stream). A fresh call usually
        # completes cleanly, so retry rather than try to repair partial JSON.
        if attempt < max_attempts:
            log.warning(
                "incomplete response (stop_reason=%s, %d chars); retrying %d/%d",
                stop_reason,
                len(response_text),
                attempt,
                max_attempts,
            )
            time.sleep(min(2**attempt, 15))
            continue
        log.warning(
            "still incomplete after %d attempts (stop_reason=%s); attempting JSON repair",
            max_attempts,
            stop_reason,
        )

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

    # Strip a trailing incomplete \uXXXX escape or lone backslash left by a
    # mid-token cutoff; otherwise every brace-closing attempt below fails.
    import re as _re

    text = _re.sub(r'\\u[0-9a-fA-F]{0,3}$', "", text)
    text = _re.sub(r"\\$", "", text)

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
