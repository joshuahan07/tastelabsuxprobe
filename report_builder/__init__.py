"""Turn defect detector output into a readable report.

Library use:
    from report_builder import build_report
    markdown = build_report("defect_detector/sample_log.json", screenshots_dir="shots/")

    # or step by step
    from report_builder import analyze, render_markdown
    report = analyze("run.json", baseline_clicks=5)
    for finding in report.findings: ...
    markdown = render_markdown(report)

Command line:
    python -m report_builder defect_detector/sample_log.json -o findings/report.md
"""

from __future__ import annotations

from pathlib import Path

from .analyze import LogError, analyze, load_log
from .baselines import DEFAULT_BASELINES_PATH, Baseline, BaselineError, find_baseline, load_baselines
from .render import render_baseline, render_finding, render_json, render_markdown, render_summary
from .schema import CATEGORIES, SEVERITIES, Finding, Report

__all__ = [
    "Baseline",
    "BaselineError",
    "CATEGORIES",
    "SEVERITIES",
    "Finding",
    "LogError",
    "Report",
    "analyze",
    "build_report",
    "find_baseline",
    "load_baselines",
    "load_log",
    "render_baseline",
    "render_finding",
    "render_json",
    "render_markdown",
    "render_summary",
]


def build_report(
    log_source: str | Path | dict,
    output_path: str | Path | None = None,
    *,
    screenshots_dir: str | Path | None = None,
    baseline_clicks: int | None = None,
    baselines_path: str | Path | None = DEFAULT_BASELINES_PATH,
    title: str | None = None,
    include_evidence: bool = True,
) -> str:
    """Analyze a log and return the markdown report; also write it if output_path is given."""
    report = analyze(log_source, baseline_clicks=baseline_clicks,
                     baselines_path=baselines_path, title=title)
    text = render_markdown(
        report,
        screenshots_dir=screenshots_dir,
        output_path=output_path,
        include_evidence=include_evidence,
    )
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return text
