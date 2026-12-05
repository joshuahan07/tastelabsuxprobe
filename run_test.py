"""Run one task from a YAML file.

    python run_test.py tasks/example.yaml
    python run_test.py tasks/example.yaml --provider anthropic --model claude-opus-5-5 --headed

Gemini (the default) reads GEMINI_API_KEY_1, _2, ... from .env and moves to the next
key when one hits its daily quota; Anthropic reads ANTHROPIC_API_KEY.

Writes reports/<category>/<site_model>/<run_id>.json plus <run_id>_screenshots/, then runs
report_builder on the log and writes findings/<category>/<site_model>/<run_id>.md.
"""

import argparse
import sys
from pathlib import Path

import yaml

from agent.loop import REPO_ROOT, DEFAULT_EFFORT, DEFAULT_PROVIDER, MAX_STEPS, Agent
from agent.models import PROVIDERS

REQUIRED_FIELDS = ["name", "category", "site_url", "task"]


def load_task(path):
    with open(path, encoding="utf-8") as f:
        task = yaml.safe_load(f)
    if not isinstance(task, dict):
        sys.exit(f"Error: {path} must contain a YAML mapping.")
    missing = [k for k in REQUIRED_FIELDS if not task.get(k)]
    if missing:
        sys.exit(f"Error: {path} is missing required field(s): {', '.join(missing)}")
    task["source_file"] = str(path)
    return task


def _post_task(args):
    phases = []
    if args.expect:   # first, so it reviews only the task's own steps
        from agent.expectation import run_expectation_check
        phases.append(run_expectation_check)
    if args.probe:
        from agent.probe import run_probe
        phases.append(run_probe)
    return phases


def main():
    parser = argparse.ArgumentParser(description="Run the UX probe agent on one task.")
    parser.add_argument("task_file", type=Path)
    parser.add_argument("--provider", default=DEFAULT_PROVIDER, choices=sorted(PROVIDERS))
    parser.add_argument("--model", default=None, help="defaults to the provider's default model")
    parser.add_argument("--effort", default=DEFAULT_EFFORT,
                        choices=["low", "medium", "high", "xhigh", "max"],
                        help="anthropic only")
    parser.add_argument("--max-steps", type=int, default=None)
    parser.add_argument("--headed", action="store_true", help="show the browser window")
    parser.add_argument("--probe", action="store_true",
                        help="experimental: after a completed task, click up to 5 off-task elements that look clickable")
    parser.add_argument("--expect", action="store_true",
                        help="experimental: after a completed task, compare it with the task's step-by-step success_criteria")
    parser.add_argument("--no-report", action="store_true", help="skip report_builder after the run")
    args = parser.parse_args()

    task = load_task(args.task_file)
    max_steps = args.max_steps or task.get("max_steps") or MAX_STEPS
    agent = Agent(task, provider=args.provider, model=args.model, effort=args.effort,
                  max_steps=max_steps, headless=not args.headed,
                  post_task=_post_task(args))
    print(f"Running '{task['name']}' on {task['site_url']} with {args.provider}/{agent.model} "
          f"(max {max_steps} steps)")
    run = agent.run_task()

    for step in run["steps"]:
        coord = step["coordinates"] or ""
        flag = "" if step["state_changed"] else "  [no state change]"
        if step.get("error_message"):
            flag += f"  [error: {step['error_message']}]"
        label = f" \"{step['target']}\"" if step.get("target") else ""
        if step["action"] == "expectation_gap":
            g = step["expectation_gap"]
            print(f"  {step['step']:>2}. GAP ({g['cause']}, seen at step {g['noticed_at_step']}): "
                  f"expected {g['expected']} | observed {g['observed']}")
            continue
        if step["action"] == "probe":
            flag = "  [responded]" if step["probe"]["responded"] else "  [NO RESPONSE]"
        print(f"  {step['step']:>2}. {step['action']:<8} {str(coord):<12}{label} {step['page_after']}{flag}")
    print(f"Outcome: {run['outcome']}")
    if run.get("final_message"):
        print(f"Final message: {run['final_message']}")
    if run.get("success_check"):
        print(f"Success check: {run['success_check']}")
    print(f"Tokens: {run['usage']}")
    if run.get("api_keys_used"):
        print(f"API keys used: {', '.join(run['api_keys_used'])}")
    print(f"Log: {agent.report_path}")

    if not args.no_report and run["steps"]:
        from report_builder import build_report
        out = REPO_ROOT / "findings" / run["category"] / run["model"] / f"{run['run_id']}.md"
        build_report(agent.report_path, out, screenshots_dir=agent.shot_dir,
                     title=f"{task['name']} ({run['model']}, agent {run['agent_model']})")
        print(f"Findings report: {out}")


if __name__ == "__main__":
    main()
