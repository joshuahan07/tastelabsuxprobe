import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
SCROLL_THRESHOLD_PX = 1500
REQUIRED_FIELDS = ["n", "action"]
CATEGORY = "discoverability"


def load_log(log_path):
    try:
        with open(log_path, "r", encoding="utf-8") as log_file:
            log_data = json.load(log_file)
    except FileNotFoundError:
        sys.exit(f"Error: log file not found: {log_path}")
    except json.JSONDecodeError as error:
        sys.exit(f"Error: log file is not valid JSON ({error})")

    if not isinstance(log_data, dict) or not isinstance(log_data.get("measurements"), list):
        sys.exit("Error: log must be a JSON object with a 'measurements' list.")

    for index, measurement in enumerate(log_data["measurements"]):
        if not isinstance(measurement, dict):
            sys.exit(f"Error: measurement at position {index} is not an object.")
        for field in REQUIRED_FIELDS:
            if field not in measurement:
                sys.exit(f"Error: measurement at position {index} is missing required field '{field}'.")
    return log_data


def page_of(signature):
    if not isinstance(signature, str) or "|" not in signature:
        return None
    url = signature.rpartition("|")[0].strip()
    return url or None


def scroll_position(measurement):
    value = measurement.get("scroll_total")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def scroll_distance(start_total, run):
    totals = [start_total] + [scroll_position(m) for m in run]
    if any(total is None for total in totals):
        return None
    if any(later < earlier for earlier, later in zip(totals, totals[1:])):
        return None
    return totals[-1] - totals[0]


def build_flag(log_data, run, found, page, distance, index):
    included = run + ([found] if found is not run[-1] else [])
    return {
        "id": f"{log_data.get('session_id', 'session')}-{CATEGORY}-{index:03d}",
        "category": CATEGORY,
        "severity": None,
        "site": log_data.get("site"),
        "task": log_data.get("task"),
        "step": run[0]["n"],
        "steps": [m["n"] for m in included],
        "page": page,
        "expected": f"Intended target is reachable within {SCROLL_THRESHOLD_PX}px of scrolling",
        "observed": (
            f"Agent scrolled {distance}px over {len(run)} scroll actions before reporting "
            f"the target found at step {found['n']}"
        ),
        "evidence": [m.get("screenshot") for m in included if m.get("screenshot")],
        "metrics": {
            "scroll_distance_px": distance,
            "scroll_actions": len(run),
            "found_at_step": found["n"],
            "threshold_px": SCROLL_THRESHOLD_PX,
        },
    }


def detect_discoverability_problems(log_data):
    flags = []
    measurements = log_data["measurements"]
    run = []
    run_page = None
    start_total = None

    def evaluate(found):
        distance = scroll_distance(start_total, run)
        if distance is not None and distance > SCROLL_THRESHOLD_PX:
            flags.append(build_flag(log_data, run, found, run_page, distance, len(flags) + 1))

    for index, measurement in enumerate(measurements):
        page = page_of(measurement.get("sig_before"))

        if measurement["action"] == "scroll":
            if page is None:
                run, run_page = [], None
                continue
            if not run or page != run_page:
                run_page = page
                start_total = scroll_position(measurements[index - 1]) if index > 0 else 0
                run = []
            run.append(measurement)
            if page_of(measurement.get("sig_after")) != run_page:
                run, run_page = [], None
                continue
            if measurement.get("target_found") is True:
                evaluate(measurement)
                run, run_page = [], None
            continue

        if run and measurement.get("target_found") is True and page == run_page:
            evaluate(measurement)
        run, run_page = [], None

    return flags


def print_results(log_data, flags):
    print("=== Discoverability Detection ===")
    print(f"Site: {log_data.get('site')}  Task: {log_data.get('task')}")
    print(f"Threshold: more than {SCROLL_THRESHOLD_PX} px of scrolling before finding target")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potential discoverability problem")
        print(f"Steps: {flag['steps'][0]}-{flag['steps'][-1]}")
        print(f"Page: {flag['page']}")
        print(f"Scroll actions: {flag['metrics']['scroll_actions']}")
        print(f"Scroll distance: {flag['metrics']['scroll_distance_px']} px")
        print(f"Target found at step: {flag['metrics']['found_at_step']}")
        print(f"Evidence: {', '.join(flag['evidence'])}")
        print("Reason: The agent scrolled a long distance before locating the intended target.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_discoverability_problems(log_data)
    print_results(log_data, flags)
