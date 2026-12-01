import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
MIN_FAILED_ATTEMPTS = 2
REQUIRED_STEP_FIELDS = ["step", "action", "page_before", "state_changed"]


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


def element_key(step):
    if step.get("target"):
        return step["target"]
    if step.get("coordinates"):
        return tuple(step["coordinates"])
    return None


def detect_dead_ends(log_data):
    flags = []
    current_run = []

    def close_run():
        if len(current_run) >= MIN_FAILED_ATTEMPTS:
            first = current_run[0]
            flags.append({
                "steps": [s["step"] for s in current_run],
                "page": first["page_before"],
                "target": first.get("target"),
                "coordinates": first.get("coordinates"),
                "failed_attempts": len(current_run),
            })

    for step in log_data["steps"]:
        is_failed_click = step["action"] == "click" and step["state_changed"] is False

        if not is_failed_click:
            close_run()
            current_run = []
            continue

        same_as_previous = (
            current_run
            and element_key(step) is not None
            and element_key(step) == element_key(current_run[-1])
            and step["page_before"] == current_run[-1]["page_before"]
        )
        if same_as_previous:
            current_run.append(step)
        else:
            close_run()
            current_run = [step]

    close_run()
    return flags


def print_results(log_data, flags):
    print("Dead End")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potential dead end")
        print(f"Steps: {flag['steps'][0]}-{flag['steps'][-1]}")
        print(f"Page: {flag['page']}")
        if flag["target"]:
            print(f"Target: {flag['target']}")
        if flag["coordinates"]:
            print(f"Coordinates: ({flag['coordinates'][0]}, {flag['coordinates'][1]})")
        print(f"Failed attempts: {flag['failed_attempts']}")
        print("Reason: Repeated clicks produced no observable state change.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_dead_ends(log_data)
    print_results(log_data, flags)
