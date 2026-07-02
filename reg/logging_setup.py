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


class _SafeFormatter(logging.Formatter):
    """Formatter that handles missing doc_id gracefully."""

    def format(self, record: logging.LogRecord) -> str:
        if not hasattr(record, "doc_id"):
            record.doc_id = "-"
        return super().format(record)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure a compact structured log format."""

    root = logging.getLogger()
    if root.handlers:
        return

    # Ensure UTF-8 output so non-ASCII content (e.g. Lithuanian characters)
    # does not crash on Windows consoles defaulting to cp1252.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        _SafeFormatter(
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

