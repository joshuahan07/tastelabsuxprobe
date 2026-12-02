import csv
import json
import sys
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).parent / "sample_log.json"
DEFAULT_BASELINES_PATH = Path(__file__).parent / "baselines.csv"
RATIO_THRESHOLD = 1.5
REQUIRED_FIELDS = ["n", "action"]
CATEGORY = "inefficient_path"
BASELINE_ROW_LABELS = ("Task:", "Clicks:", "Completed:")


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


def cell(values, index):
    return values[index] if index < len(values) else ""


def parse_completed(value, line_no):
    lowered = value.lower()
    if lowered == "yes":
        return True
    if lowered == "no":
        return False
    if lowered == "":
        return None
    raise ValueError(f"block starting line {line_no}: unrecognized Completed value {value!r}")


def add_block(baselines, block):
    line_no = block["line"]
    for label in ("Task:", "Clicks:"):
        if label not in block:
            raise ValueError(f"block starting line {line_no}: missing '{label}' row")

    sites = block["Site:"]
    tasks = block["Task:"]
    clicks = block["Clicks:"]
    completed = block.get("Completed:", [])
    width = max(len(sites), len(tasks), len(clicks), len(completed))

    for index in range(width):
        site = cell(sites, index)
        task = cell(tasks, index)
        clicks_raw = cell(clicks, index)
        completed_raw = cell(completed, index)
        column = index + 2

        if not site:
            if task or clicks_raw or completed_raw:
                raise ValueError(f"block starting line {line_no}, column {column}: values without a site")
            continue
        if not task:
            raise ValueError(f"block starting line {line_no}, column {column}: site {site!r} has no task")
        if not (clicks_raw.isascii() and clicks_raw.isdigit()):
            raise ValueError(
                f"block starting line {line_no}, column {column}: clicks for {site!r} / {task!r} "
                f"is not a nonnegative integer ({clicks_raw!r})"
            )

        key = (site, task)
        if key in baselines:
            raise ValueError(f"duplicate benchmark for {site!r} / {task!r} (block starting line {line_no})")
        baselines[key] = {
            "clicks": int(clicks_raw),
            "completed": parse_completed(completed_raw, line_no),
        }


def parse_baselines(rows):
    baselines = {}
    block = None

    for line_no, row in enumerate(rows, start=1):
        cells = [value.strip() for value in row]
        if not any(cells):
            if block is not None:
                add_block(baselines, block)
            block = None
            continue

        label, values = cells[0], cells[1:]
        if label == "Site:":
            if block is not None:
                add_block(baselines, block)
            block = {"line": line_no, "Site:": values}
        elif block is None:
            raise ValueError(f"line {line_no}: {label!r} row appears before any 'Site:' row")
        elif label in BASELINE_ROW_LABELS:
            if label in block:
                raise ValueError(f"line {line_no}: duplicate {label!r} row in block starting line {block['line']}")
            block[label] = values

    if block is not None:
        add_block(baselines, block)
    return baselines


def load_baselines(csv_path):
    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as csv_file:
            return parse_baselines(csv.reader(csv_file))
    except FileNotFoundError:
        sys.exit(f"Error: baselines file not found: {csv_path}")
    except ValueError as error:
        sys.exit(f"Error: malformed baselines file: {error}")


def count_clicks(log_data):
    return sum(1 for m in log_data["measurements"] if m["action"] == "click")


def compare_with_baseline(log_data, baselines):
    site = log_data.get("site")
    task = log_data.get("task")
    comparison = {
        "site": site,
        "task": task,
        "observed_clicks": count_clicks(log_data),
        "total_actions": len(log_data["measurements"]),
        "baseline_clicks": None,
        "status": None,
    }

    if not site or not task:
        comparison["status"] = "missing_identifiers"
        return comparison

    benchmark = baselines.get((site, task))
    if benchmark is None:
        comparison["status"] = "missing_benchmark"
        return comparison

    comparison["baseline_clicks"] = benchmark["clicks"]
    if benchmark["completed"] is not True:
        comparison["status"] = "benchmark_not_completed"
    elif log_data.get("task_completed") is not True:
        comparison["status"] = "task_not_completed"
    else:
        comparison["status"] = "compared"
    return comparison


def build_flag(log_data, comparison):
    baseline = comparison["baseline_clicks"]
    observed = comparison["observed_clicks"]
    excess = observed - baseline
    clicks = [m for m in log_data["measurements"] if m["action"] == "click"]

    if baseline == 0:
        ratio = None
        percent = None
        expected = "Task can be completed with 0 clicks, as in the human benchmark"
        observed_text = (
            f"Agent used {observed} clicks where the human benchmark used none; "
            "a clickable alternative may still be a reasonable path"
        )
    else:
        ratio = round(observed / baseline, 2)
        percent = round((observed / baseline - 1) * 100)
        expected = f"Task completed in about {baseline} clicks, as in the human benchmark"
        observed_text = f"Agent used {observed} clicks ({ratio}x the human benchmark)"

    return {
        "id": f"{log_data.get('session_id', 'session')}-{CATEGORY}-001",
        "category": CATEGORY,
        "severity": None,
        "site": comparison["site"],
        "task": comparison["task"],
        "step": None,
        "steps": [m["n"] for m in clicks],
        "page": None,
        "expected": expected,
        "observed": observed_text,
        "evidence": [m.get("screenshot") for m in clicks if m.get("screenshot")],
        "metrics": {
            "clicks": observed,
            "total_actions": comparison["total_actions"],
            "baseline_clicks": baseline,
            "excess_clicks": excess,
            "click_ratio": ratio,
            "percent_increase": percent,
            "zero_click_baseline": baseline == 0,
            "threshold_ratio": RATIO_THRESHOLD,
        },
    }


def detect_inefficient_path(log_data, baselines):
    comparison = compare_with_baseline(log_data, baselines)
    if comparison["status"] != "compared":
        return [], comparison

    baseline = comparison["baseline_clicks"]
    observed = comparison["observed_clicks"]
    if baseline == 0:
        flagged = observed > 0
    else:
        flagged = observed / baseline >= RATIO_THRESHOLD
    return ([build_flag(log_data, comparison)] if flagged else []), comparison


def print_results(log_data, flags, comparison):
    print("=== Inefficient Path Detection ===")
    print(f"Site: {comparison['site']}  Task: {comparison['task']}")
    print(f"Threshold: observed clicks >= {RATIO_THRESHOLD}x human baseline clicks")
    print()

    status = comparison["status"]
    if status == "missing_identifiers":
        print("Comparison skipped: the log does not provide both 'site' and 'task'.")
    elif status == "missing_benchmark":
        print(f"Comparison skipped: no human benchmark for site {comparison['site']!r} "
              f"and task {comparison['task']!r} in the baselines file.")
    elif status == "benchmark_not_completed":
        print("Comparison skipped: the human benchmark for this site and task is not marked as completed.")
    elif status == "task_not_completed":
        print("Comparison skipped: the agent did not complete the task, so a completed-task")
        print("efficiency comparison is not meaningful.")
    if status != "compared":
        print(f"Observed clicks: {comparison['observed_clicks']} "
              f"(total actions: {comparison['total_actions']})")
        print("No inefficiency result (not evaluated).")
        return

    if not flags:
        print(f"Human baseline: {comparison['baseline_clicks']} clicks, "
              f"observed clicks: {comparison['observed_clicks']}")
        print("No defects detected.")
    for flag in flags:
        metrics = flag["metrics"]
        if metrics["zero_click_baseline"]:
            print("[FLAG] Potential inefficient path (deviation from zero-click benchmark)")
        else:
            print("[FLAG] Potential inefficient path")
        print(f"Human baseline: {metrics['baseline_clicks']} clicks")
        print(f"Observed clicks: {metrics['clicks']} (total actions: {metrics['total_actions']})")
        print(f"Excess clicks: {metrics['excess_clicks']}")
        if metrics["zero_click_baseline"]:
            print("Click ratio: not applicable (baseline is 0)")
            print("Note: the human completed this task without clicking; a clickable")
            print("      alternative may still be a reasonable path.")
        else:
            print(f"Click ratio: {metrics['click_ratio']:.2f}x")
            print(f"Increase over baseline: {metrics['percent_increase']}%")
        print()
    print(f"Total flags detected: {len(flags)}")


if __name__ == "__main__":
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG_PATH
    baselines_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_BASELINES_PATH
    log_data = load_log(log_path)
    baselines = load_baselines(baselines_path)
    flags, comparison = detect_inefficient_path(log_data, baselines)
    print_results(log_data, flags, comparison)
