"""The standard shape every defect finding is converted into.

Each detector in defect_detector/ returns its own flag dict with different
keys. `Finding` is the common format the report is rendered from, and the
format written out by `--format json` (so a future web page can read it).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

CATEGORIES = (
    "dead_end",
    "discoverability_failure",
    "unclear_interaction",
    "unhelpful_error",
    "inefficient_path",
)

CATEGORY_LABELS = {
    "dead_end": "Dead end",
    "discoverability_failure": "Discoverability failure",
    "unclear_interaction": "Unclear interaction",
    "unhelpful_error": "Unhelpful error",
    "inefficient_path": "Inefficient path",
}

SEVERITIES = ("high", "medium", "low")
SEVERITY_RANK = {name: rank for rank, name in enumerate(SEVERITIES)}


@dataclass
class Finding:
    category: str                  # one of CATEGORIES
    severity: str                  # one of SEVERITIES
    page: str | None               # URL path where it happened, None for whole-run findings
    steps: list[int]               # every log step involved, in order
    summary: str                   # plain-English explanation for the report
    screenshot_step: int | None    # which step's screenshot best shows the problem
    evidence: dict[str, Any] = field(default_factory=dict)  # raw detector output

    def __post_init__(self):
        if self.category not in CATEGORIES:
            raise ValueError(f"unknown category {self.category!r}")
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")

    @property
    def label(self) -> str:
        return CATEGORY_LABELS[self.category]

    @property
    def first_step(self) -> int | None:
        return self.steps[0] if self.steps else None

    def sort_key(self):
        # Most severe first, then in the order they happened; whole-run findings last.
        return (SEVERITY_RANK[self.severity], self.first_step is None, self.first_step or 0)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Report:
    title: str
    log_path: str | None
    total_steps: int
    observed_clicks: int
    baseline_clicks: int | None
    findings: list[Finding]
    baseline: dict[str, Any] | None = None   # the matching human run from baselines.csv
    baseline_source: str | None = None       # "baselines.csv", "override", "log", or None
    warnings: list[str] = field(default_factory=list)  # detectors that could not run, etc.
    metadata: dict[str, Any] = field(default_factory=dict)  # task/site/model if the log has them

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
