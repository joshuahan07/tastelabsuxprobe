"""Run the whole pipeline: every site x task -> agent run -> report -> summary.

    python runner/run_analysis.py                          # everything (needs ANTHROPIC_API_KEY)
    python runner/run_analysis.py --category ecommerce     # one category
    python runner/run_analysis.py --category ecommerce --site-model claude-code --task purchase-an-item
    python runner/run_analysis.py --report-only            # rebuild reports from existing logs

For each run this writes
    reports/<category>/<model>/<task>_<timestamp>.json (+ _screenshots/)
    findings/<category>/<model>/<task>.md
and at the end findings/summary.md, one row per run.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent.browser import Browser  # noqa: E402
from agent.loop import run_task  # noqa: E402
from agent.model import DEFAULT_AGENT_MODEL, DEFAULT_EFFORT, ClaudeModel, Model, check_access  # noqa: E402
from agent.tasks import (  # noqa: E402
    CATEGORIES, REPORTS_DIR, SITE_MODELS, Site, Task, find_site, load_tasks, slugify,
)
from report_builder import analyze, render_markdown  # noqa: E402
from report_builder.schema import CATEGORIES as DEFECT_CATEGORIES  # noqa: E402

FINDINGS_DIR = REPO_ROOT / "findings"


@dataclass
class RunSummary:
    category: str
    site_model: str
    task: str
    outcome: str                # done / give_up / max_steps / error / skipped
    steps: int = 0
    clicks: int = 0
    baseline_clicks: int | None = None
    findings: dict[str, int] | None = None
    log_path: Path | None = None
    report_path: Path | None = None
    note: str | None = None


def plan(category: str | None, site_model: str | None, task_filter: str | None,
         sites_dir: Path | None = None, tasks_dir: Path | None = None) -> list[tuple[Site | None, Task, str, str | None]]:
    """(site, task, model, skip_reason) for every combination selected by the filters."""
    kwargs_sites = {"sites_dir": sites_dir} if sites_dir else {}
    kwargs_tasks = {"tasks_dir": tasks_dir} if tasks_dir else {}
    out = []
    for cat in ([category] if category else CATEGORIES):
        tasks = load_tasks(cat, **kwargs_tasks)
        if task_filter:
            tasks = [t for t in tasks if t.slug == slugify(task_filter)]
        for model in ([site_model] if site_model else SITE_MODELS):
            try:
                site = find_site(cat, model, **kwargs_sites)
                reason = None
            except FileNotFoundError as e:
                site, reason = None, str(e)
            for task in tasks:
                out.append((site, task, model, reason))
    return out


def report_for(log_path: Path, screenshots_dir: Path, report_path: Path) -> RunSummary:
    report = analyze(log_path)
    text = render_markdown(report, screenshots_dir=screenshots_dir, output_path=report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(text, encoding="utf-8")
    log = json.loads(log_path.read_text(encoding="utf-8"))
    counts = {c: 0 for c in DEFECT_CATEGORIES}
    for f in report.findings:
        counts[f.category] += 1
    return RunSummary(
        category=log.get("category", "?"),
        site_model=log.get("model", "?"),
        task=log.get("task", "?"),
        outcome=log.get("outcome") or "?",
        steps=report.total_steps,
        clicks=report.observed_clicks,
        baseline_clicks=report.baseline_clicks,
        findings=counts,
        log_path=log_path,
        report_path=report_path,
        note=log.get("final_message") if log.get("outcome") == "error" else None,
    )


def run_pipeline(
    *,
    model_factory: Callable[[Site, Task], Model],
    category: str | None = None,
    site_model: str | None = None,
    task: str | None = None,
    max_steps: int | None = None,
    reports_dir: Path = REPORTS_DIR,
    findings_dir: Path = FINDINGS_DIR,
    sites_dir: Path | None = None,
    tasks_dir: Path | None = None,
    browser: Browser | None = None,
    headless: bool = True,
    verbose: bool = True,
) -> list[RunSummary]:
    """Run every selected site x task, write each report, then findings/summary.md.

    One browser is shared by the whole batch (each run gets a fresh context).
    Pass `browser` to use one that is already started.
    """
    if browser is None:
        with Browser(headless=headless) as own:
            return run_pipeline(
                model_factory=model_factory, category=category, site_model=site_model, task=task,
                max_steps=max_steps, reports_dir=reports_dir, findings_dir=findings_dir,
                sites_dir=sites_dir, tasks_dir=tasks_dir, browser=own, verbose=verbose,
            )
    summaries = []
    for site, t, model_name, skip in plan(category, site_model, task, sites_dir, tasks_dir):
        if site is None:
            summaries.append(RunSummary(t.category, model_name, t.name, "skipped", note=skip))
            if verbose:
                print(f"skip {t.category}/{model_name} {t.name}: {skip}", flush=True)
            continue
        if verbose:
            print(f"\n== {site.label} / {t.name}", flush=True)
        try:
            result = run_task(t, site, model_factory(site, t), max_steps=max_steps, browser=browser,
                              out_dir=reports_dir / site.category / site.model, verbose=verbose)
            summary = report_for(result.log_path, result.screenshots_dir,
                                 findings_dir / site.category / site.model / f"{t.slug}.md")
        except Exception as e:  # one broken site shouldn't stop the batch
            traceback.print_exc()
            summary = RunSummary(site.category, site.model, t.name, "error", note=f"{type(e).__name__}: {e}")
        summaries.append(summary)
        if verbose:
            print(f"-> {summary.outcome}, {summary.clicks} clicks, "
                  f"{sum((summary.findings or {}).values())} findings: {summary.report_path}", flush=True)
    write_summary(summaries, findings_dir / "summary.md")
    return summaries


def rebuild_reports(reports_dir: Path = REPORTS_DIR, findings_dir: Path = FINDINGS_DIR) -> list[RunSummary]:
    """Re-run the detectors on the newest log of every category/model/task."""
    newest: dict[tuple[str, str, str], Path] = {}
    for log_path in sorted(reports_dir.glob("*/*/*.json")):
        log = json.loads(log_path.read_text(encoding="utf-8"))
        key = (log.get("category"), log.get("model"), slugify(log.get("task", "")))
        if None in key:
            continue
        if key not in newest or log_path.stat().st_mtime >= newest[key].stat().st_mtime:
            newest[key] = log_path
    summaries = []
    for (cat, model, slug), log_path in sorted(newest.items()):
        shots = log_path.with_name(log_path.stem + "_screenshots")
        summaries.append(report_for(log_path, shots, findings_dir / cat / model / f"{slug}.md"))
    write_summary(summaries, findings_dir / "summary.md")
    return summaries


def _rel(path: Path | None, base: Path) -> str:
    if path is None:
        return ""
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(path)


def write_summary(summaries: list[RunSummary], path: Path) -> None:
    short = {"dead_end": "Dead end", "discoverability_failure": "Discover.", "unclear_interaction": "Unclear",
             "unhelpful_error": "Error msg", "inefficient_path": "Inefficient"}
    lines = [
        "# UX probe: all runs",
        "",
        "One row per site and task. Findings columns count detector flags; see each report for details.",
        "",
        "| Category | Site | Task | Outcome | Steps | Clicks (human) | "
        + " | ".join(short[c] for c in DEFECT_CATEGORIES) + " | Report |",
        "|---|---|---|---|---|---|" + "---|" * len(DEFECT_CATEGORIES) + "---|",
    ]
    for s in summaries:
        human = "?" if s.baseline_clicks is None else s.baseline_clicks
        counts = " | ".join(str((s.findings or {}).get(c, "")) for c in DEFECT_CATEGORIES)
        link = f"[report]({_rel(s.report_path, path.parent)})" if s.report_path else (s.note or "")
        lines.append(f"| {s.category} | {s.site_model} | {s.task} | {s.outcome} | {s.steps} | "
                     f"{s.clicks} ({human}) | {counts} | {link} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--site-model", choices=SITE_MODELS)
    parser.add_argument("--task", help="task name or slug")
    parser.add_argument("--agent-model", default=DEFAULT_AGENT_MODEL)
    parser.add_argument("--effort", default=DEFAULT_EFFORT, choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--max-steps", type=int, help="override every task's step limit")
    parser.add_argument("--headed", action="store_true", help="show the browser window")
    parser.add_argument("--report-only", action="store_true",
                        help="don't run the agent; rebuild reports from the newest logs in reports/")
    args = parser.parse_args(argv)

    if args.report_only:
        summaries = rebuild_reports()
    else:
        problem = check_access(args.agent_model)
        if problem:
            print(f"error: {problem}", file=sys.stderr)
            return 1
        summaries = run_pipeline(
            model_factory=lambda site, task: ClaudeModel(model=args.agent_model, effort=args.effort),
            category=args.category, site_model=args.site_model, task=args.task, max_steps=args.max_steps,
            headless=not args.headed,
        )
    print(f"\n{len(summaries)} runs; summary in {FINDINGS_DIR / 'summary.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
