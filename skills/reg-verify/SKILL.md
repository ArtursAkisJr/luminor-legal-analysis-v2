# reg-verify

Deterministic citation verification: every claim must be traceable to its source article text.

## Method

1. Load the article index (`index/{doc_id}.json`)
2. For each field in each sector:
   - Look up the cited article in the index by label
   - If using model judge: send the claim + article text to Claude for verdict
   - Set field status: `supported`, `unsupported`, or `needs_human`
3. Claims citing articles not in the index are flagged `needs_human`

## Why Deterministic Lookup, Not RAG

RAG uses similarity search, which might return a neighbouring article instead of the cited one. Citation verification needs the exact article text, not the most similar passage. The article index provides O(1) lookup by label.

## Verification Verdicts

| Verdict | Meaning |
|---------|---------|
| `supported` | The claim is directly stated in or clearly implied by the article text |
| `unsupported` | The claim cannot be derived from the article text |
| `needs_human` | Ambiguous — requires legal interpretation that could go either way |

## Gate Rule

No claim ships without a verifiable citation. Unsupported claims are flagged, not silently published. The lawyer view shows verdict + article text for fast human review.
