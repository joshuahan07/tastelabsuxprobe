"""Run Jay's detectors on a step log and turn their raw flags into Findings.

All of this is deterministic: severity comes from fixed thresholds and the
summary text is filled in from the log, no model calls.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .baselines import (
    DEFAULT_BASELINES_PATH,
    Baseline,
    BaselineError,
    find_baseline,
    load_baselines,
)
from .schema import Finding, Report

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from defect_detector import (  # noqa: E402
    dead_end,
    discoverability,
    inefficient_path,
    unclear_interaction,
    unhelpful_error,
)

# Severity thresholds. A finding meets "high" at or above the first number,
# "medium" at or above the second, otherwise "low".
DEAD_END_ATTEMPTS = (3, 2)
UNHELPFUL_ERROR_ATTEMPTS = (3, 2)
DISCOVERABILITY_SCROLL_PX = (3000, 1500)
INEFFICIENT_PATH_RATIO = (2.5, 1.5)
UNCLEAR_INTERACTION_SECONDS = (2.0, 4.0)  # lower is worse: faster bounce = more obviously wrong


class LogError(ValueError):
    """The log file is missing, unreadable, or not in the expected shape."""


def _grade(value: float, thresholds: tuple[float, float]) -> str:
    high, medium = thresholds
    if value >= high:
        return "high"
    if value >= medium:
        return "medium"
    return "low"


def _grade_inverse(value: float, thresholds: tuple[float, float]) -> str:
    high, medium = thresholds
    if value <= high:
        return "high"
    if value <= medium:
        return "medium"
    return "low"


# --- Making log values readable -------------------------------------------

_CONTROL_SUFFIXES = ("button", "link", "checkbox", "field", "icon", "input", "dropdown", "tab", "toggle")


def describe_target(target: Any) -> str:
    """'place_order_button' -> 'the Place Order button'; [x, y] -> 'the spot at (x, y)'."""
    if not target:
        return "an unlabeled element"
    if isinstance(target, (list, tuple)):
        return f"the spot at ({target[0]}, {target[1]})"
    if " " in str(target).strip():
        # The agent's own wording, e.g. "Add to bag button": keep it as written.
        return f"the {target}" if str(target).split()[-1].lower() in _CONTROL_SUFFIXES else f"“{target}”"
    words = str(target).replace("-", "_").split("_")
    kind = None
    if len(words) > 1 and words[-1].lower() in _CONTROL_SUFFIXES:
        kind = words.pop().lower()
    name = " ".join(w if w.isupper() else w.capitalize() for w in words if w)
    return f"the {name} {kind}" if kind else f"“{name}”"


def describe_page(path: str | None) -> str:
    """'/checkout' -> 'Checkout page'; '/products/wh-1000/reviews' -> 'Reviews page'."""
    if path is None:
        return "Whole run"
    segments = [s for s in path.replace("#", "/").strip("/").split("/") if s]
    if not segments:
        return "Home page"
    return segments[-1].replace("-", " ").replace("_", " ").capitalize() + " page"


def _step_range(steps: list[int]) -> str:
    if not steps:
        return ""
    if len(steps) == 1:
        return f"step {steps[0]}"
    return f"steps {steps[0]}–{steps[-1]}"


def _times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


# --- Loading --------------------------------------------------------------

def load_log(source: str | Path | dict) -> dict:
    """Accept a path to a JSON log or an already-parsed log dict.

    The log is the detectors' format: a JSON object with a `measurements` list
    (see defect_detector/sample_log.json and agent/loop.py).
    """
    if isinstance(source, dict):
        log = source
    else:
        path = Path(source)
        try:
            log = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as e:
            raise LogError(f"log file not found: {path}") from e
        except json.JSONDecodeError as e:
            raise LogError(f"log file is not valid JSON: {e}") from e
    if not isinstance(log, dict) or not isinstance(log.get("measurements"), list):
        raise LogError("log must be a JSON object with a 'measurements' list")
    for i, m in enumerate(log["measurements"]):
        if not isinstance(m, dict) or "n" not in m or "action" not in m:
            raise LogError(f"measurement at position {i} needs at least 'n' and 'action'")
    return log


def _by_step(log: dict) -> dict[int, dict]:
    return {m["n"]: m for m in log["measurements"]}


def _target_of(log: dict, step: int | None) -> Any:
    """The model's name for what it acted on at `step`, else its click coordinates."""
    m = _by_step(log).get(step) or {}
    return m.get("target") or m.get("coords")


# --- Converting each detector's flags into Findings -----------------------

def _dead_end_findings(log: dict) -> list[Finding]:
    out = []
    for flag in dead_end.detect_dead_ends(log):
        n = flag["metrics"]["failed_attempts"]
        target = describe_target(_target_of(log, flag["steps"][0]))
        out.append(Finding(
            category="dead_end",
            severity=_grade(n, DEAD_END_ATTEMPTS),
            page=flag["page"],
            steps=flag["steps"],
            screenshot_step=flag["steps"][-1],
            summary=(
                f"The agent clicked {target} {_times(n)} in a row and nothing on the "
                f"screen changed. With no visible response, it couldn't tell whether "
                f"the click registered or what to do instead."
            ),
            evidence=flag,
        ))
    return out


def _unhelpful_error_findings(log: dict) -> list[Finding]:
    steps_by_number = _by_step(log)
    out = []
    for flag in unhelpful_error.detect_unhelpful_errors(log):
        n = flag["metrics"]["attempts"]
        target = describe_target(_target_of(log, flag["steps"][0]))
        summary = (
            f"The agent clicked {target} {_times(n)}. Each time the page said "
            f"\"{flag['metrics']['error_message']}\" without saying what was wrong, so it kept "
            f"retrying the same thing."
        )
        # Say how it finally got unstuck, if the very next step shows it.
        after = steps_by_number.get(flag["steps"][-1] + 1)
        if after and after["action"] in ("click", "input") and after.get("target"):
            summary += (
                f" It only moved on at step {after['n']} by using "
                f"{describe_target(after['target'])}, which the error never pointed to."
            )
        out.append(Finding(
            category="unhelpful_error",
            severity=_grade(n, UNHELPFUL_ERROR_ATTEMPTS),
            page=flag["page"],
            steps=flag["steps"],
            screenshot_step=flag["steps"][-1],
            summary=summary,
            evidence=flag,
        ))
    return out


def _discoverability_findings(log: dict) -> list[Finding]:
    out = []
    for flag in discoverability.detect_discoverability_problems(log):
        m = flag["metrics"]
        px = m["scroll_distance_px"]
        found = m["found_at_step"]
        out.append(Finding(
            category="discoverability_failure",
            severity=_grade(px, DISCOVERABILITY_SCROLL_PX),
            page=flag["page"],
            steps=flag["steps"],
            screenshot_step=found,
            summary=(
                f"The agent scrolled {m['scroll_actions']} times ({px:,} px) before what it "
                f"needed came into view at step {found}. It was buried well below the fold."
            ),
            evidence=flag,
        ))
    return out


def _unclear_interaction_findings(log: dict) -> list[Finding]:
    out = []
    for flag in unclear_interaction.detect_unclear_interactions(log):
        m = flag["metrics"]
        secs = m["elapsed_seconds"]
        click_step, back_step = flag["steps"]
        out.append(Finding(
            category="unclear_interaction",
            severity=_grade_inverse(secs, UNCLEAR_INTERACTION_SECONDS),
            page=m["original_page"],
            steps=[click_step, back_step],
            screenshot_step=click_step,
            summary=(
                f"The agent clicked {describe_target(_target_of(log, click_step))}, landed on "
                f"`{m['destination_page']}`, and went back {secs:g} s later. The "
                f"control didn't lead where it looked like it would."
            ),
            evidence=flag,
        ))
    return out


def _inefficient_path_findings(log: dict, baseline_clicks: int, warnings: list[str]) -> list[Finding]:
    # The detector looks the baseline up by (site, task); hand it the already-resolved
    # count under the log's own key so -b overrides and alias matching keep working.
    site = log.get("site") or "this site"
    task = log.get("task") or "this task"
    baselines = {(site, task): {"clicks": baseline_clicks, "completed": True}}
    flags, comparison = inefficient_path.detect_inefficient_path({**log, "site": site, "task": task}, baselines)
    if comparison["status"] == "task_not_completed":
        warnings.append("inefficient_path detector skipped: the agent did not complete the task")

    out = []
    for flag in flags:
        m = flag["metrics"]
        ratio = m["click_ratio"]
        if m["zero_click_baseline"]:
            summary = (f"The agent needed {m['clicks']} clicks to finish the task; a human did it "
                       f"without clicking at all (by scrolling).")
            severity = "medium" if m["clicks"] >= 2 else "low"
        else:
            summary = (f"The agent needed {m['clicks']} clicks to finish the task; a human did it in "
                       f"{m['baseline_clicks']}. That's {ratio:.1f}x as many ({m['excess_clicks']} extra).")
            severity = _grade(ratio, INEFFICIENT_PATH_RATIO)
        out.append(Finding(
            category="inefficient_path",
            severity=severity,
            page=None,
            steps=[],
            screenshot_step=None,
            summary=summary,
            evidence=flag,
        ))
    return out


# --- Public entry point ---------------------------------------------------

def _resolve_baseline(
    log: dict,
    baseline_clicks: int | None,
    baselines_path: str | Path | None,
    warnings: list[str],
) -> tuple[int | None, Baseline | None, str | None]:
    """Pick the human click count to compare against, and say where it came from.

    Order: an explicit baseline_clicks override, then the matching row of
    defect_detector/baselines.csv (the human-walked runs), then the log's own
    "human_baseline_clicks" key. Returns (clicks, matched Baseline, source).
    """
    matched = None
    category, model = log.get("category"), log.get("model")
    site = log.get("site")
    if (not category or not model) and isinstance(site, str) and "-" in site:
        # Older logs only carry the CSV's site label, e.g. "Ecommerce-Gemini".
        category, model = site.split("-", 1)
    if baselines_path is not None:
        try:
            matched = find_baseline(
                load_baselines(baselines_path),
                category=category,
                model=model,
                task=log.get("task"),
            )
        except BaselineError as e:
            warnings.append(str(e))
        else:
            if matched is None and category and model and log.get("task"):
                warnings.append(
                    f"no human baseline in {Path(baselines_path).name} for "
                    f"{category} / {model} / \"{log['task']}\""
                )

    if baseline_clicks is not None:
        return baseline_clicks, matched, "override"
    if matched is not None and matched.clicks is not None:
        return matched.clicks, matched, "baselines.csv"
    if log.get("human_baseline_clicks") is not None:
        return log["human_baseline_clicks"], matched, "log"
    return None, matched, None


def analyze(
    log_source: str | Path | dict,
    *,
    baseline_clicks: int | None = None,
    baselines_path: str | Path | None = DEFAULT_BASELINES_PATH,
    title: str | None = None,
) -> Report:
    """Run every detector on a log and return a Report of standardized Findings.

    The human baseline for the inefficient-path check comes from
    defect_detector/baselines.csv, matched on the log's "category", "model" and
    "task" keys. baseline_clicks overrides it; the log's own
    "human_baseline_clicks" key is the last fallback. With no baseline at all,
    the inefficient-path check is skipped with a warning.

    baselines_path: a different baselines CSV, or None to not read one.
    """
    log = load_log(log_source)
    log_path = None if isinstance(log_source, dict) else str(log_source)
    warnings: list[str] = []

    baseline_clicks, baseline, baseline_source = _resolve_baseline(
        log, baseline_clicks, baselines_path, warnings,
    )

    runners = [
        ("dead_end", lambda: _dead_end_findings(log)),
        ("unhelpful_error", lambda: _unhelpful_error_findings(log)),
        ("discoverability", lambda: _discoverability_findings(log)),
        ("unclear_interaction", lambda: _unclear_interaction_findings(log)),
    ]
    if baseline_clicks is not None:
        runners.append(("inefficient_path",
                        lambda: _inefficient_path_findings(log, baseline_clicks, warnings)))
    else:
        warnings.append(
            "inefficient_path detector skipped: no human baseline (add category/model/task "
            "to the log so it matches defect_detector/baselines.csv, or pass -b)"
        )
    findings: list[Finding] = []
    for name, run in runners:
        try:
            findings.extend(run())
        except KeyError as e:
            # One detector needing a field the log lacks shouldn't sink the whole report.
            warnings.append(f"{name} detector skipped: log measurements are missing field {e}")

    findings.sort(key=Finding.sort_key)

    metadata = {k: log[k] for k in ("task", "site", "category", "model") if k in log}
    if title is None:
        title = f"UX findings: {metadata['task']}" if "task" in metadata else "UX findings"

    return Report(
        title=title,
        log_path=log_path,
        total_steps=len(log["measurements"]),
        observed_clicks=sum(1 for m in log["measurements"] if m.get("action") == "click"),
        baseline_clicks=baseline_clicks,
        baseline=baseline.to_dict() if baseline else None,
        baseline_source=baseline_source,
        findings=findings,
        warnings=warnings,
        metadata=metadata,
    )
