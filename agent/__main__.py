"""Run one task on one site: python -m agent --category C --site-model M --task "Task name"."""

from __future__ import annotations

import argparse
import sys

from .loop import run_task
from .model import DEFAULT_AGENT_MODEL, DEFAULT_EFFORT, ClaudeModel, check_access
from .tasks import CATEGORIES, SITE_MODELS, TaskError, find_site, find_task, load_task


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent", description=__doc__)
    parser.add_argument("--category", choices=CATEGORIES, required=True)
    parser.add_argument("--site-model", choices=SITE_MODELS, required=True,
                        help="which generated site to test (folder under sites/<category>/)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--task", help="task name or slug from tasks/<category>/")
    group.add_argument("--task-file", help="path to a task YAML file")
    parser.add_argument("--agent-model", default=DEFAULT_AGENT_MODEL, help="Claude model that drives the agent")
    parser.add_argument("--effort", default=DEFAULT_EFFORT, choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--max-steps", type=int, help="override the task's step limit")
    parser.add_argument("--run-id", help="name for the log file (default: <task>_<timestamp>)")
    parser.add_argument("--out-dir", help="default: reports/<category>/<site-model>/")
    parser.add_argument("--headed", action="store_true", help="show the browser window")
    args = parser.parse_args(argv)

    try:
        task = load_task(args.task_file) if args.task_file else find_task(args.category, args.task)
        site = find_site(args.category, args.site_model)
    except (TaskError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    problem = check_access(args.agent_model)
    if problem:
        print(f"error: {problem}", file=sys.stderr)
        return 1
    model = ClaudeModel(model=args.agent_model, effort=args.effort)
    print(f"{site.label} / {task.name} with {model.name}", flush=True)
    result = run_task(task, site, model, out_dir=args.out_dir, run_id=args.run_id,
                      max_steps=args.max_steps, headless=not args.headed, verbose=True)
    print(f"{result.log['outcome']} after {result.log['steps_taken']} actions -> {result.log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
