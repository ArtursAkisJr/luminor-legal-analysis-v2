PYTHON ?= python
PIP ?= $(PYTHON) -m pip
DOC_ID ?= example-eu

.PHONY: install lint test run-one run-all dry-run

install:
	$(PIP) install -e ".[dev]"

lint:
	$(PYTHON) -m compileall -q reg orchestrator tests

test:
	$(PYTHON) -m unittest discover -s tests

run-one:
	$(PYTHON) -m orchestrator.run_doc --doc-id $(DOC_ID)

run-all:
	$(PYTHON) -m orchestrator.run_corpus

dry-run:
	$(PYTHON) -m orchestrator.run_corpus --dry-run

