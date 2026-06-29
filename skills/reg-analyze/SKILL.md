# reg-analyze

The methodological heart of the pipeline. Reads a full legal document in one context pass and produces a structured Cell covering all three sectors.

## Method

1. Load the full markdown text into context (typically 15-50K words — fits with room to spare)
2. Apply the question battery (11 fields) for all three sectors simultaneously
3. Every claim must cite its article reference
4. "Not addressed" is a valid, first-class answer
5. The discovery field (other_material_discovery) catches findings the battery would not have prompted

## Why Full-Context, Not Chunks

Chunked retrieval fragments cross-references between articles. A provision in Article 22 may modify the scope of Article 16. Reading the whole law preserves these connections.

Example: the Lithuanian Alternative Fuels Law's Article 16 blend mandate is a supplier duty, but Article 22(2)'s ICE van registration ban hits all sectors directly. A chunk-based approach aimed at "manufacturing energy obligations" would find Art 16 and misattribute it as a manufacturing duty, while missing Art 22(2) entirely.

## Three Sectors in One Pass

Analyzing all three sectors together (manufacturing, retail/wholesale, agriculture) is deliberate:
- One read is cheaper than three
- Cross-sector findings (e.g., discovering fuel retail duties while searching for manufacturing) are captured automatically
- The "applies to whom" test routes each finding to the correct sector column

## Output

A Cell JSON object with all sectors populated, every claim sourced to an article, status set to "supported" (to be verified by reg-verify).

## References

- [questions.md](references/questions.md) — the 11-field question battery
- [sectors.md](references/sectors.md) — sector definitions and routing rules
