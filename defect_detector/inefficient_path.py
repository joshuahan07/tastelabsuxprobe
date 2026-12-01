import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
HUMAN_BASELINE_CLICKS = 6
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


def detect_inefficient_path(log_data):
    baseline = HUMAN_BASELINE_CLICKS
    observed = count_clicks(log_data)
    ratio = observed / baseline
    if ratio < RATIO_THRESHOLD:
        return []

    return [{
        "baseline_clicks": baseline,
        "observed_clicks": observed,
        "excess_clicks": observed - baseline,
        "click_ratio": ratio,
        "percent_increase": (ratio - 1) * 100,
    }]


def print_results(log_data, flags):
    observed = count_clicks(log_data)

    print("Inefficient Path")
    print(f"Threshold: observed clicks >= {RATIO_THRESHOLD}x baseline")
    print()

    if not flags:
        print(f"Human baseline: {HUMAN_BASELINE_CLICKS} clicks, observed clicks: {observed}")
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
    flags = detect_inefficient_path(log_data)
    print_results(log_data, flags)
