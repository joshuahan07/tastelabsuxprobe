import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from report_builder.baselines import (  # noqa: E402
    DEFAULT_BASELINES_PATH,
    BaselineError,
    find_baseline,
    load_baselines,
)

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
HUMAN_BASELINE_CLICKS = 6  # last-resort placeholder when no real baseline is found
RATIO_THRESHOLD = 1.5 
REQUIRED_STEP_FIELDS = ["step", "action"]


def load_log(log_path):
    try:
        with open(log_path, "r", encoding="utf-8") as log_file:
            log_data = json.load(log_file)
    except FileNotFoundError:
        sys.exit(f"Error: log file not found: {log_path}")
    except json.JSONDecodeError as error:
        sys.exit(f"Error: log file is not valid JSON ({error})")

    if not isinstance(log_data, dict) or "steps" not in log_data:
        sys.exit("Error: log must be a JSON object with a 'steps' key.")
    if not isinstance(log_data["steps"], list):
        sys.exit("Error: 'steps' must be a list.")

    for index, step in enumerate(log_data["steps"]):
        for field in REQUIRED_STEP_FIELDS:
            if field not in step:
                sys.exit(f"Error: step at position {index} is missing required field '{field}'.")
    return log_data


def count_clicks(log_data):
    return sum(1 for step in log_data["steps"] if step["action"] == "click")


def resolve_baseline(log_data, baselines_path=DEFAULT_BASELINES_PATH):
    """Human click count for this run, and where it came from.

    Order: the matching row of baselines/baselines.csv (by the log's category,
    model and task), then the log's "human_baseline_clicks" key, then the
    HUMAN_BASELINE_CLICKS placeholder.
    """
    try:
        match = find_baseline(
            load_baselines(baselines_path),
            category=log_data.get("category"),
            model=log_data.get("model"),
            task=log_data.get("task"),
        )
    except BaselineError as error:
        print(f"Warning: {error}", file=sys.stderr)
        match = None
    if match is not None and match.clicks is not None:
        return match.clicks, f"baselines.csv ({match.site_label}, \"{match.task}\")"
    if log_data.get("human_baseline_clicks") is not None:
        return log_data["human_baseline_clicks"], "log's human_baseline_clicks"
    return HUMAN_BASELINE_CLICKS, "placeholder default (no matching baseline found)"


def detect_inefficient_path(log_data, baseline=None):
    if baseline is None:
        baseline = HUMAN_BASELINE_CLICKS
    observed = count_clicks(log_data)
    # Some tasks need no clicks at all (scroll-only); compare against 1 so the ratio is defined.
    ratio = observed / max(baseline, 1)
    if ratio < RATIO_THRESHOLD:
        return []

    return [{
        "baseline_clicks": baseline,
        "observed_clicks": observed,
        "excess_clicks": observed - baseline,
        "click_ratio": ratio,
        "percent_increase": (ratio - 1) * 100,
    }]


def print_results(log_data, flags, baseline, source):
    observed = count_clicks(log_data)

    print("Inefficient Path")
    print(f"Threshold: observed clicks >= {RATIO_THRESHOLD}x baseline")
    print(f"Baseline source: {source}")
    print()

    if not flags:
        print(f"Human baseline: {baseline} clicks, observed clicks: {observed}")
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potential inefficient path")
        print(f"Human baseline: {flag['baseline_clicks']} clicks")
        print(f"Observed clicks: {flag['observed_clicks']}")
        print(f"Excess clicks: {flag['excess_clicks']}")
        print(f"Click ratio: {flag['click_ratio']:.2f}x")
        print(f"Increase over baseline: {flag['percent_increase']:.0f}%")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    if len(sys.argv) > 2:
        baseline, source = int(sys.argv[2]), "command line override"
    else:
        baseline, source = resolve_baseline(log_data)
    flags = detect_inefficient_path(log_data, baseline)
    print_results(log_data, flags, baseline, source)
