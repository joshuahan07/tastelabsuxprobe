"""Render a Report as markdown (one section per finding, screenshots inline)."""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path

from .analyze import _step_range, describe_page
from .schema import CATEGORY_LABELS, SEVERITIES, Finding, Report

DEFAULT_SCREENSHOT_PATTERN = "step_{step:02d}.png"


def _screenshot_markdown(
    finding: Finding,
    screenshots_dir: Path | None,
    pattern: str,
    output_dir: Path,
) -> str:
    if finding.screenshot_step is None:
        return ""
    name = pattern.format(step=finding.screenshot_step)
    if screenshots_dir is None:
        return f"_Screenshot: `{name}` (no screenshot folder given)_"
    image = screenshots_dir / name
    if not image.exists():
        return f"_Screenshot `{name}` not found in `{screenshots_dir}`_"
    # Link relative to where the markdown file lives so the image renders there.
    rel = Path(os.path.relpath(image.resolve(), output_dir.resolve())).as_posix()
    return f"![Step {finding.screenshot_step}]({rel})"


def _evidence_markdown(evidence: dict) -> str:
    lines = ["<details><summary>Raw detector output</summary>", "", "| Field | Value |", "|---|---|"]
    for key, value in evidence.items():
        if isinstance(value, float):
            value = f"{value:.2f}"
        text = str(value).replace("|", "\\|")
        lines.append(f"| `{key}` | {text} |")
    lines += ["", "</details>"]
    return "\n".join(lines)


def render_finding(
    finding: Finding,
    *,
    screenshots_dir: Path | None = None,
    screenshot_pattern: str = DEFAULT_SCREENSHOT_PATTERN,
    output_dir: Path = Path("."),
    include_evidence: bool = True,
) -> str:
    where = describe_page(finding.page)
    if finding.page:
        where += f" (`{finding.page}`)"
    if finding.steps:
        where += f", {_step_range(finding.steps)}"

    parts = [
        f"## {finding.label} · {finding.severity.capitalize()}",
        f"**{where}**",
    ]
    shot = _screenshot_markdown(finding, screenshots_dir, screenshot_pattern, output_dir)
    if shot:
        parts.append(shot)
    parts.append(finding.summary)
    if include_evidence and finding.evidence:
        parts.append(_evidence_markdown(finding.evidence))
    return "\n\n".join(parts)


def _first_sentence(text: str) -> str:
    # Split on sentence-ending punctuation followed by a capital, so quoted
    # error text like "Invalid input." mid-sentence doesn't cut it short.
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])", text, maxsplit=1)[0]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render_summary(report: Report) -> str:
    """A short overview at the top: totals, the worst problem, and where problems cluster."""
    findings = report.findings
    lines = ["## Summary", ""]

    clicks = f"used {_plural(report.observed_clicks, 'click')}"
    if report.baseline_clicks:
        ratio = report.observed_clicks / report.baseline_clicks
        clicks += f" against {report.baseline_clicks} for a human ({ratio:.1f}×)"
    elif report.baseline_clicks == 0:
        clicks += " where a human needed none"

    if not findings:
        lines.append(
            f"Over {_plural(report.total_steps, 'step')} the agent {clicks} "
            f"and ran into no detectable UX problems."
        )
        return "\n".join(lines)

    by_severity = Counter(f.severity for f in findings)
    severity_text = ", ".join(
        f"{by_severity[s]} {s}" for s in SEVERITIES if by_severity[s]
    )
    lines += [
        f"Over {_plural(report.total_steps, 'step')} the agent {clicks} and ran into "
        f"**{_plural(len(findings), 'UX problem')}** ({severity_text}).",
        "",
    ]

    worst = findings[0]  # already sorted most severe first
    where = describe_page(worst.page)
    if worst.steps:
        where += f", {_step_range(worst.steps)}"
    lines.append(
        f"- **Most serious:** {worst.label} ({worst.severity}) on {where}. "
        f"{_first_sentence(worst.summary)}"
    )

    pages = Counter(describe_page(f.page) for f in findings if f.page)
    if pages:
        lines.append("- **Where:** " + ", ".join(
            f"{page} ({_plural(n, 'finding')})" for page, n in pages.most_common()
        ))

    categories = Counter(f.category for f in findings)
    lines.append("- **Types:** " + ", ".join(
        CATEGORY_LABELS[c] + (f" ×{n}" if n > 1 else "") for c, n in categories.items()
    ))
    return "\n".join(lines)


def render_baseline(report: Report) -> str:
    """The matching human run from defect_detector/baselines.csv, side by side with the agent."""
    b = report.baseline
    if not b:
        return ""
    yes_no = {True: "Yes", False: "No", None: "?"}
    lines = [
        "## Human baseline",
        "",
        f"From `defect_detector/baselines.csv` ({b['site_label']}, \"{b['task']}\")"
        + (", overridden with `-b` for the click comparison" if report.baseline_source == "override" else "")
        + ".",
        "",
        "| | Human | Agent |",
        "|---|---|---|",
        f"| Clicks | {'?' if b['clicks'] is None else b['clicks']} | {report.observed_clicks} |",
        f"| Scrolled | {b['scrolled'] or '?'} | |",
        f"| Pages visited | {'?' if b['pages_visited'] is None else b['pages_visited']} | |",
        f"| Went backward | {yes_no[b['went_backward']]} | |",
        f"| Completed | {yes_no[b['completed']]} | |",
    ]
    notes = [n for n in (b.get("notes"), b.get("category_notes")) if n]
    if notes:
        lines += [""] + [f"> {n}" for n in notes]
    return "\n".join(lines)


def render_markdown(
    report: Report,
    *,
    screenshots_dir: str | Path | None = None,
    screenshot_pattern: str = DEFAULT_SCREENSHOT_PATTERN,
    output_path: str | Path | None = None,
    include_evidence: bool = True,
) -> str:
    """Build the full markdown report.

    output_path is only used to make image links relative to the file being
    written; pass it if you're saving the result somewhere other than cwd.
    """
    shots = Path(screenshots_dir) if screenshots_dir else None
    out_dir = Path(output_path).parent if output_path else Path(".")

    lines = [f"# {report.title}", ""]
    meta = [f"**{k.capitalize()}:** {v}" for k, v in report.metadata.items()]
    if report.log_path:
        meta.append(f"**Log:** `{report.log_path}`")
    if meta:
        lines += [" · ".join(meta), ""]

    lines += [render_summary(report), ""]

    human = render_baseline(report)
    if human:
        lines += [human, ""]

    if report.findings:
        lines += ["## All findings", ""]
        lines += ["| # | Category | Severity | Where |", "|---|---|---|---|"]
        for i, f in enumerate(report.findings, 1):
            where = describe_page(f.page)
            if f.steps:
                where += f", {_step_range(f.steps)}"
            lines.append(f"| {i} | {CATEGORY_LABELS[f.category]} | {f.severity.capitalize()} | {where} |")
        lines.append("")

    for w in report.warnings:
        lines += [f"> ⚠️ {w}", ""]

    for f in report.findings:
        lines += [
            "---",
            "",
            render_finding(
                f,
                screenshots_dir=shots,
                screenshot_pattern=screenshot_pattern,
                output_dir=out_dir,
                include_evidence=include_evidence,
            ),
            "",
        ]

    return "\n".join(lines).rstrip() + "\n"


def render_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2) + "\n"
