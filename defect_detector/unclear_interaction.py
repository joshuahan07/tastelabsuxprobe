import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
MAX_SECONDS_BEFORE_BACK = 5.0 
REQUIRED_STEP_FIELDS = ["step", "timestamp", "action", "page_before", "page_after"]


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


def detect_unclear_interactions(log_data):
    flags = []
    steps = log_data["steps"]

    for click_step, next_step in zip(steps, steps[1:]):
        navigated = (
            click_step["action"] == "click"
            and click_step["page_after"] is not None
            and click_step["page_after"] != click_step["page_before"]
        )
        if not navigated:
            continue

        went_back = (
            next_step["action"] == "back"
            and next_step["page_before"] == click_step["page_after"]
            and next_step["page_after"] == click_step["page_before"]
        )
        if not went_back:
            continue

        elapsed = next_step["timestamp"] - click_step["timestamp"]
        if elapsed <= MAX_SECONDS_BEFORE_BACK:
            flags.append({
                "click_step": click_step["step"],
                "back_step": next_step["step"],
                "original_page": click_step["page_before"],
                "destination_page": click_step["page_after"],
                "target": click_step.get("target") or click_step.get("coordinates"),
                "elapsed_seconds": round(elapsed, 2),
            })

    return flags


def print_results(log_data, flags):
    print("Unclear Interaction")
    print(f"Threshold: back navigation within {MAX_SECONDS_BEFORE_BACK} seconds")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potential unclear interaction")
        print(f"Click step: {flag['click_step']}")
        print(f"Back step: {flag['back_step']}")
        print(f"Clicked target: {flag['target']}")
        print(f"Original page: {flag['original_page']}")
        print(f"Destination page: {flag['destination_page']}")
        print(f"Time before going back: {flag['elapsed_seconds']} s")
        print("Reason: User navigated back almost immediately; the link may not have")
        print("        led where they expected.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_unclear_interactions(log_data)
    print_results(log_data, flags)
