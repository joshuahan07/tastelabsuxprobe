import json
import math
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
CLICK_TOLERANCE_PX = 15
MIN_FAILED_ATTEMPTS = 2
REQUIRED_FIELDS = ["n", "action"]
CATEGORY = "dead_end"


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


def valid_coords(coords):
    if not isinstance(coords, (list, tuple)) or len(coords) != 2:
        return False
    return all(
        isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        for value in coords
    )


def coordinates_match(coords_a, coords_b):
    if not valid_coords(coords_a) or not valid_coords(coords_b):
        return False
    return math.dist(coords_a, coords_b) <= CLICK_TOLERANCE_PX


def page_of(signature):
    if not isinstance(signature, str) or "|" not in signature:
        return None
    url = signature.rpartition("|")[0].strip()
    return url or None


def state_changed(measurement):
    before = measurement.get("sig_before")
    after = measurement.get("sig_after")
    if before is None or after is None:
        return None
    return before != after


def scroll_position(measurement):
    value = measurement.get("scroll_total")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def same_context(a, b):
    page_a = page_of(a.get("sig_before"))
    scroll_a = scroll_position(a)
    return (
        page_a is not None
        and page_a == page_of(b.get("sig_before"))
        and scroll_a is not None
        and scroll_a == scroll_position(b)
    )


def is_failed_click(measurement):
    return (
        measurement["action"] == "click"
        and valid_coords(measurement.get("coords"))
        and state_changed(measurement) is False
        and not measurement.get("error_message")
    )


def build_flag(log_data, run, index):
    first = run[0]
    page = page_of(first.get("sig_before"))
    return {
        "id": f"{log_data.get('session_id', 'session')}-{CATEGORY}-{index:03d}",
        "category": CATEGORY,
        "severity": None,
        "site": log_data.get("site"),
        "task": log_data.get("task"),
        "step": first["n"],
        "steps": [m["n"] for m in run],
        "page": page,
        "expected": "Clicking an element produces a visible response or state change",
        "observed": (
            f"{len(run)} consecutive clicks within {CLICK_TOLERANCE_PX}px of "
            f"({first['coords'][0]}, {first['coords'][1]}) left the page signature unchanged "
            "and no error was reported"
        ),
        "evidence": [m.get("screenshot") for m in run if m.get("screenshot")],
        "metrics": {
            "failed_attempts": len(run),
            "coords": [list(m["coords"]) for m in run],
            "max_distance_px": round(max(math.dist(first["coords"], m["coords"]) for m in run), 1),
        },
    }


def detect_dead_ends(log_data):
    flags = []
    run = []

    def close_run():
        if len(run) >= MIN_FAILED_ATTEMPTS:
            flags.append(build_flag(log_data, run, len(flags) + 1))

    for measurement in log_data["measurements"]:
        if not is_failed_click(measurement):
            close_run()
            run = []
            continue

        if run and coordinates_match(run[0]["coords"], measurement["coords"]) and same_context(run[0], measurement):
            run.append(measurement)
        else:
            close_run()
            run = [measurement]

    close_run()
    return flags


def print_results(log_data, flags):
    print("=== Dead End Detection ===")
    print(f"Site: {log_data.get('site')}  Task: {log_data.get('task')}")
    print(f"Click tolerance: {CLICK_TOLERANCE_PX} px")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potential dead end")
        print(f"Steps: {flag['steps'][0]}-{flag['steps'][-1]}")
        print(f"Page: {flag['page']}")
        print(f"Coordinates: {', '.join(f'({x}, {y})' for x, y in flag['metrics']['coords'])}")
        print(f"Max distance from first click: {flag['metrics']['max_distance_px']} px")
        print(f"Failed attempts: {flag['metrics']['failed_attempts']}")
        print(f"Evidence: {', '.join(flag['evidence'])}")
        print("Reason: Repeated clicks produced no detected state change and no error.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_dead_ends(log_data)
    print_results(log_data, flags)
