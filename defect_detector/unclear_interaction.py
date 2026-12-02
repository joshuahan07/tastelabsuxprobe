import json
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
MAX_SECONDS_BEFORE_BACK = 5.0
REQUIRED_FIELDS = ["n", "action"]
CATEGORY = "unclear_interaction"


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


def parse_timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def navigated(measurement):
    before = page_of(measurement.get("sig_before"))
    after = page_of(measurement.get("sig_after"))
    return (
        measurement["action"] == "click"
        and before is not None
        and after is not None
        and before != after
    )


def returned_to(click, back):
    return (
        back["action"] == "back"
        and page_of(back.get("sig_before")) == page_of(click.get("sig_after"))
        and page_of(back.get("sig_after")) == page_of(click.get("sig_before"))
    )


def build_flag(log_data, click, back, elapsed, index):
    original = page_of(click.get("sig_before"))
    destination = page_of(click.get("sig_after"))
    return {
        "id": f"{log_data.get('session_id', 'session')}-{CATEGORY}-{index:03d}",
        "category": CATEGORY,
        "severity": None,
        "site": log_data.get("site"),
        "task": log_data.get("task"),
        "step": click["n"],
        "steps": [click["n"], back["n"]],
        "page": original,
        "expected": "Clicked element leads where its appearance suggests",
        "observed": (
            f"Click at {tuple(click['coords']) if click.get('coords') else 'unknown coordinates'} "
            f"navigated from {original} to {destination}; agent went back after {elapsed}s"
        ),
        "evidence": [m.get("screenshot") for m in (click, back) if m.get("screenshot")],
        "metrics": {
            "coords": click.get("coords"),
            "original_page": original,
            "destination_page": destination,
            "elapsed_seconds": elapsed,
            "threshold_seconds": MAX_SECONDS_BEFORE_BACK,
            "reasoning": click.get("reasoning"),
        },
    }


def detect_unclear_interactions(log_data):
    flags = []
    measurements = log_data["measurements"]

    for click, back in zip(measurements, measurements[1:]):
        if not navigated(click) or not returned_to(click, back):
            continue

        click_time = parse_timestamp(click.get("timestamp"))
        back_time = parse_timestamp(back.get("timestamp"))
        if click_time is None or back_time is None:
            continue

        elapsed = round((back_time - click_time).total_seconds(), 2)
        if 0 <= elapsed <= MAX_SECONDS_BEFORE_BACK:
            flags.append(build_flag(log_data, click, back, elapsed, len(flags) + 1))

    return flags


def print_results(log_data, flags):
    print("=== Unclear Interaction Detection ===")
    print(f"Site: {log_data.get('site')}  Task: {log_data.get('task')}")
    print(f"Threshold: back navigation within {MAX_SECONDS_BEFORE_BACK} seconds")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        metrics = flag["metrics"]
        print("[FLAG] Potential unclear interaction")
        print(f"Click step: {flag['steps'][0]}")
        print(f"Back step: {flag['steps'][1]}")
        print(f"Click coordinates: {tuple(metrics['coords']) if metrics['coords'] else 'unknown'}")
        print(f"Agent reasoning: {metrics['reasoning']}")
        print(f"Original page: {metrics['original_page']}")
        print(f"Destination page: {metrics['destination_page']}")
        print(f"Time before going back: {metrics['elapsed_seconds']} s")
        print(f"Evidence: {', '.join(flag['evidence'])}")
        print("Reason: The agent navigated back almost immediately; the element may not have")
        print("        led where expected. (Possible issue, not definitive proof.)")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_unclear_interactions(log_data)
    print_results(log_data, flags)
