import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
MIN_ATTEMPTS = 2  
REQUIRED_STEP_FIELDS = ["step", "action", "page_before", "error_message"]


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


def is_same_retry(previous, current):
    return (
        current["action"] == previous["action"]
        and element_key(current) is not None
        and element_key(current) == element_key(previous)
        and current["page_before"] == previous["page_before"]
        and current["error_message"] == previous["error_message"]
    )


def detect_unhelpful_errors(log_data):
    flags = []
    steps = log_data["steps"]
    i = 0

    while i < len(steps):
        if not steps[i]["error_message"]:
            i += 1
            continue

        attempts = [steps[i]]
        j = i + 1
        while j < len(steps) and is_same_retry(attempts[-1], steps[j]):
            attempts.append(steps[j])
            j += 1

        if len(attempts) >= MIN_ATTEMPTS:
            first = attempts[0]
            flags.append({
                "steps": [s["step"] for s in attempts],
                "action": first["action"],
                "target": first.get("target") or first.get("coordinates"),
                "page": first["page_before"],
                "error_message": first["error_message"],
                "attempts": len(attempts),
            })
        i = j

    return flags


def print_results(log_data, flags):
    print("Unhelpful Error Message")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potentially unhelpful error message")
        print(f"Steps: {flag['steps'][0]}-{flag['steps'][-1]}")
        print(f"Page: {flag['page']}")
        print(f"Action: {flag['action']} on {flag['target']}")
        print(f"Error message: \"{flag['error_message']}\"")
        print(f"Attempts with same error: {flag['attempts']}")
        print("Reason: User retried the same action without correcting anything,")
        print("        suggesting the error did not explain how to fix the problem.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_unhelpful_errors(log_data)
    print_results(log_data, flags)
