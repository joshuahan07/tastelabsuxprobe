import json
import math
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
CLICK_TOLERANCE_PX = 15
MIN_ATTEMPTS = 2
REQUIRED_FIELDS = ["n", "action"]
CATEGORY = "unhelpful_error"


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


def normalize_error(message):
    if not isinstance(message, str):
        return None
    normalized = " ".join(message.split()).lower()
    return normalized or None


def is_error_click(measurement):
    return (
        measurement["action"] == "click"
        and valid_coords(measurement.get("coords"))
        and normalize_error(measurement.get("error_message")) is not None
    )


def is_same_retry(first, current):
    return (
        is_error_click(current)
        and coordinates_match(first["coords"], current["coords"])
        and same_context(first, current)
        and normalize_error(current["error_message"]) == normalize_error(first["error_message"])
    )


def build_flag(log_data, attempts, index):
    first = attempts[0]
    return {
        "id": f"{log_data.get('session_id', 'session')}-{CATEGORY}-{index:03d}",
        "category": CATEGORY,
        "severity": None,
        "site": log_data.get("site"),
        "task": log_data.get("task"),
        "step": first["n"],
        "steps": [m["n"] for m in attempts],
        "page": page_of(first.get("sig_before")),
        "expected": "Error message explains what is wrong and how to fix it",
        "observed": (
            f"Error reads '{first['error_message'].strip()}', agent retried the same click "
            f"{len(attempts)} times without a corrective action in between"
        ),
        "evidence": [m.get("screenshot") for m in attempts if m.get("screenshot")],
        "metrics": {
            "attempts": len(attempts),
            "coords": [list(m["coords"]) for m in attempts],
            "error_message": first["error_message"].strip(),
        },
    }


def detect_unhelpful_errors(log_data):
    flags = []
    measurements = log_data["measurements"]
    i = 0

    while i < len(measurements):
        if not is_error_click(measurements[i]):
            i += 1
            continue

        attempts = [measurements[i]]
        j = i + 1
        while j < len(measurements) and is_same_retry(attempts[0], measurements[j]):
            attempts.append(measurements[j])
            j += 1

        if len(attempts) >= MIN_ATTEMPTS:
            flags.append(build_flag(log_data, attempts, len(flags) + 1))
        i = j

    return flags


def print_results(log_data, flags):
    print("=== Unhelpful Error Message Detection ===")
    print(f"Site: {log_data.get('site')}  Task: {log_data.get('task')}")
    print(f"Click tolerance: {CLICK_TOLERANCE_PX} px")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potentially unhelpful error message")
        print(f"Steps: {flag['steps'][0]}-{flag['steps'][-1]}")
        print(f"Page: {flag['page']}")
        print(f"Coordinates: {', '.join(f'({x}, {y})' for x, y in flag['metrics']['coords'])}")
        print(f"Error message: \"{flag['metrics']['error_message']}\"")
        print(f"Attempts with same error: {flag['metrics']['attempts']}")
        print(f"Evidence: {', '.join(flag['evidence'])}")
        print("Reason: The same action was retried without correction and the same error")
        print("        persisted, suggesting the message did not explain how to fix it.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_unhelpful_errors(log_data)
    print_results(log_data, flags)
