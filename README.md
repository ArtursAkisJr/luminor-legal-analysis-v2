# luminor-legal-analysis-v2

Skeleton pipeline for regulation impact analysis across EU, Estonia, Latvia, and Lithuania.

This repository intentionally contains orchestration, configuration, schemas, and runnable stubs only. Domain logic for parsing, prompts, model calls, verification, embeddings, retrieval, rendering, methodology skills, and the JSON cell schema is left for Claude-owned implementation.

## Setup

1. Create and activate a Python 3.11+ environment.
2. Install the package:

```sh
make install
```

3. Copy `.env.example` to `.env` and fill in real secrets and model IDs. Confirm every model ID exists in the target account before running model-backed stages.

## Commands

```sh
make dry-run
make run-one DOC_ID=example-eu
make run-all
make test
make lint
```

`make dry-run` validates the manifest shape and prints the planned per-document stage order without calling any model-backed or domain implementation.

`make run-one` proves the wiring reaches the first Claude-owned stub and fails with a clear `NotImplementedError`.

## Pipeline

Each document is processed in its own fresh run:

```text
ingest -> analyze -> verify -> enrich -> render
```

Parallelism is across documents, controlled by `CONCURRENCY`. Per-document retry attempts are controlled by `MAX_RETRIES`.

