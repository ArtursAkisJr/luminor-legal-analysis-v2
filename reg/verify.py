"""Cell verification: deterministic article lookup + optional model judge."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import anthropic

from reg.config import PROJECT_ROOT, settings
from reg.schema import Cell, Field, SectorBlock, Sectors, Source

logger = logging.getLogger(__name__)


def _load_article_index(index_path: str) -> dict[str, str]:
    """Load article index and build a lookup: normalized label -> article text."""
    idx_data = json.loads(Path(index_path).read_text(encoding="utf-8"))
    lookup: dict[str, str] = {}
    for entry in idx_data:
        label = entry["article"]  # "Art 16"
        lookup[label] = entry["text"]
        # Also index sub-article references: "Art 16" covers "Art 16(2)", "Art 16(6)" etc.
        # We store the parent article text for any sub-reference
    return lookup


def _normalize_article_ref(ref: str) -> str:
    """Normalize an article reference to match index labels.

    "Art 16(6)" -> "Art 16"
    "Art 23(8)" -> "Art 23"
    "Art 201" -> "Art 201"
    "15" -> "Art 15"
    """
    ref = ref.strip()
    # If it's just a number, add "Art " prefix
    if re.match(r"^\d+", ref) and not ref.startswith("Art"):
        ref = f"Art {ref}"
    # Strip sub-article references: Art 16(6) -> Art 16
    m = re.match(r"(Art\s+\d+\d*)", ref)
    if m:
        return m.group(1)
    return ref


def _verify_claim_with_model(
    claim: str, article_text: str, article_ref: str
) -> str:
    """Use Claude to judge if a claim is supported by the article text.

    Returns: "supported", "unsupported", or "needs_human"
    """
    prompt_path = PROJECT_ROOT / "prompts" / "verify.md"
    prompt_template = prompt_path.read_text(encoding="utf-8")

    user_message = (
        f"{prompt_template}\n\n"
        f"---\n\n"
        f"## Claim\n{claim}\n\n"
        f"## Article Reference\n{article_ref}\n\n"
        f"## Article Text\n{article_text}"
    )

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    message = client.messages.create(
        model=settings.verify_model,
        max_tokens=500,
        messages=[{"role": "user", "content": user_message}],
        system="You are a legal citation verifier. Respond ONLY with valid JSON.",
    )

    response_text = message.content[0].text.strip()
    if response_text.startswith("```"):
        lines = response_text.split("\n")
        lines = [l for l in lines[1:] if l.strip() != "```"]
        response_text = "\n".join(lines)

    result = json.loads(response_text)
    return result.get("verdict", "needs_human")


def _verify_field(
    field: Field,
    article_lookup: dict[str, str],
    use_model_judge: bool = True,
) -> Field:
    """Verify a single field's sources against the article index."""
    if field.status == "not_addressed" or not field.sources:
        return field

    all_supported = True
    any_needs_human = False
    verified_sources: list[Source] = []

    for source in field.sources:
        normalized_ref = _normalize_article_ref(source.article)
        article_text = article_lookup.get(normalized_ref)

        if article_text is None:
            # Article not found in index — flag for human review
            any_needs_human = True
            verified_sources.append(source)
            continue

        if use_model_judge and field.value:
            verdict = _verify_claim_with_model(
                claim=field.value,
                article_text=article_text,
                article_ref=source.article,
            )
            if verdict == "unsupported":
                all_supported = False
            elif verdict == "needs_human":
                any_needs_human = True
        # else: if no model judge, trust the source exists in index = supported

        verified_sources.append(source)

    # Determine overall field status
    if not all_supported:
        new_status = "unsupported"
    elif any_needs_human:
        new_status = "needs_human"
    else:
        new_status = "supported"

    return Field(
        value=field.value,
        sources=verified_sources,
        status=new_status,
        authored_by=field.authored_by,
    )


def _verify_sector(
    sector: SectorBlock,
    article_lookup: dict[str, str],
    use_model_judge: bool,
) -> SectorBlock:
    """Verify all fields in a sector block."""
    verified_fields = {}
    for field_name, field in sector.fields.items():
        verified_fields[field_name] = _verify_field(
            field, article_lookup, use_model_judge
        )
    return SectorBlock(fields=verified_fields, key_articles=sector.key_articles)


def verify_cell(cell: Cell, index_path: str, use_model_judge: bool = False) -> Cell:
    """Verify each source against the exact article index.

    Inputs:
        cell: Draft Cell produced by analyze.
        index_path: Path to the article index JSON produced by ingest.
        use_model_judge: If True, call Claude API for each claim (expensive).
                         If False (default), only check article exists in index.
    Outputs:
        Verified Cell with field statuses updated.
    """
    article_lookup = _load_article_index(index_path)

    if use_model_judge:
        logger.info("verify: model judge ENABLED — will make API calls per source")
    else:
        logger.info("verify: deterministic only — checking article refs exist in index")

    verified_sectors = Sectors(
        manufacturing=_verify_sector(
            cell.sectors.manufacturing, article_lookup, use_model_judge
        ),
        retail_wholesale=_verify_sector(
            cell.sectors.retail_wholesale, article_lookup, use_model_judge
        ),
        agriculture=_verify_sector(
            cell.sectors.agriculture, article_lookup, use_model_judge
        ),
    )

    # Update provenance
    verified_provenance = cell.provenance.model_copy(update={"phase": "verified"})

    return cell.model_copy(
        update={
            "sectors": verified_sectors,
            "provenance": verified_provenance,
        }
    )
