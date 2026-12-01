import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
SCROLL_THRESHOLD_PX = 1500
REQUIRED_STEP_FIELDS = ["step", "action", "page_before"]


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


def detect_discoverability_problems(log_data):
    flags = []
    scroll_steps = []
    total_distance = 0 
    search_page = None 

    def evaluate(found_step):
        if scroll_steps and total_distance > SCROLL_THRESHOLD_PX:
            steps = [s["step"] for s in scroll_steps]
            if found_step["step"] not in steps:
                steps.append(found_step["step"])
            flags.append({
                "steps": steps,
                "page": search_page,
                "total_scroll_distance": total_distance,
                "scroll_actions": len(scroll_steps),
                "target_found": found_step.get("target") or "(unnamed target)",
                "found_at_step": found_step["step"],
            })

    for step in log_data["steps"]:
        page = step["page_before"]

        if step["action"] == "scroll":
            if page != search_page:
                scroll_steps, total_distance, search_page = [], 0, page
            scroll_steps.append(step)
            total_distance += abs(step.get("scroll_distance") or 0)
            if step.get("target_found") is True:
                evaluate(step)
                scroll_steps, total_distance, search_page = [], 0, None
            continue

        if step.get("target_found") is True and page == search_page:
            evaluate(step)

        scroll_steps, total_distance, search_page = [], 0, None

    return flags


def print_results(log_data, flags):
    print("Discoverability")
    print(f"Threshold: more than {SCROLL_THRESHOLD_PX} px of scrolling before finding target")
    print()
    if not flags:
        print("No defects detected.")
    for flag in flags:
        print("[FLAG] Potential discoverability problem")
        print(f"Steps: {flag['steps'][0]}-{flag['steps'][-1]}")
        print(f"Page: {flag['page']}")
        print(f"Scroll actions: {flag['scroll_actions']}")
        print(f"Total scroll distance: {flag['total_scroll_distance']} px")
        print(f"Target found: {flag['target_found']} (step {flag['found_at_step']})")
        print("Reason: User scrolled a long distance before locating the intended target.")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    log_data = load_log(log_path)
    flags = detect_discoverability_problems(log_data)
    print_results(log_data, flags)
