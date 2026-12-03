"""File-based entry points shared by the CLI and the MCP server."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .bid_leveling import level_bids
from .compliance import check_compliance
from .documents import load
from .llm import LLM, GeminiLLM
from .schemas import BidLevelingResult, ComplianceResult, ScopeItem


def resolve(path: str) -> Path:
    """Only read files under DATA_ROOT, so a calling agent cannot read secrets."""
    root = Path(os.getenv("DATA_ROOT", ".")).resolve()
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        raise ValueError(f"{path!r} is outside DATA_ROOT")
    if not full.is_file():
        raise ValueError(f"File not found: {path!r}")
    return full


def run_level_bids(scope_file: str, bid_files: list[str],
                   plugs_file: str | None = None, llm: LLM | None = None) -> BidLevelingResult:
    scope = [ScopeItem.model_validate(x)
             for x in json.loads(resolve(scope_file).read_text())]
    docs = [load(resolve(p)) for p in bid_files]
    if len({d.name for d in docs}) != len(docs):
        raise ValueError("Bid file names must be unique")
    plugs = json.loads(resolve(plugs_file).read_text()) if plugs_file else None
    return level_bids(docs, scope, llm or GeminiLLM(), plugs)


def run_compliance(spec_file: str, submittal_file: str,
                   llm: LLM | None = None) -> ComplianceResult:
    return check_compliance(load(resolve(spec_file)), load(resolve(submittal_file)),
                            llm or GeminiLLM())
