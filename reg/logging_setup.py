"""Structured logging helpers for per-document pipeline runs."""

from __future__ import annotations

import logging
import sys


class DocumentAdapter(logging.LoggerAdapter):
    """Logger adapter that attaches a document id to every record."""

    def process(self, msg: str, kwargs: dict) -> tuple[str, dict]:
        extra = kwargs.setdefault("extra", {})
        extra.setdefault("doc_id", self.extra.get("doc_id", "-"))
        return msg, kwargs


def configure_logging(level: int = logging.INFO) -> None:
    """Configure a compact structured log format."""

    root = logging.getLogger()
    if root.handlers:
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)s doc_id=%(doc_id)s %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    root.addHandler(handler)
    root.setLevel(level)


def get_document_logger(doc_id: str) -> DocumentAdapter:
    """Return a logger adapter scoped to one document run."""

    configure_logging()
    return DocumentAdapter(logging.getLogger("reg.pipeline"), {"doc_id": doc_id})

