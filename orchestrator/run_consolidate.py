"""Run the consolidation stage over all analyzed cells."""

from __future__ import annotations

import argparse
import json

from reg.consolidate import consolidate


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Consolidate all analyzed cells into corpus-wide views."
    )
    parser.add_argument(
        "--cells-dir",
        default=None,
        help="Directory of cell JSON files (defaults to the configured cells dir).",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Skip the LLM deadline-calendar extraction (deterministic artifacts only).",
    )
    args = parser.parse_args()

    result = consolidate(args.cells_dir, use_llm=not args.no_llm)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
