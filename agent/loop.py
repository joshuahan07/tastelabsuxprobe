"""The agent loop: screenshot -> model -> action -> repeat, writing a step log.

Each run writes, under reports/<category>/<model>/:

    <run_id>.json                    the step log the detectors read
    <run_id>_screenshots/step_01.png the screen the model saw when choosing action 1
                         step_02.png ...
                         final.png   the screen after the last action

Step log format (the shape defect_detector/ reads; see sample_log.json):

    top level   session_id, site ("Ecommerce-Claude", as in baselines.csv), task,
                task_completed, category, model (the site's model folder),
                agent_model, outcome, ...
    measurements[i]
      n                 action number, from 1
      action            click | input | key | scroll | back
      coords            [x, y] for clicks, else null
      target            the model's own name for what it acted on (never an element id)
      input_value       typed text / key name
      reasoning         the model's one-line reason
      screenshot        path of step_NN.png, relative to the log file
      sig_before/after  "<page>|<screen id>": page is the URL path (log only, never shown
                        to the model); screen id goes up by one whenever the screenshot
                        visibly changes, so equal signatures mean nothing visible happened
      state_changed     sig_before != sig_after
      scroll_total      cumulative px scrolled by scroll actions so far
      timestamp         ISO time the action was performed
      error_message     error text the model saw on screen *after* this action
      target_found      whether the model could see what it needed *after* this action

error_message and target_found describe the result of action n, which the model
only sees on the next screenshot, so they are filled in from step n+1's answer.

Run one task from the command line:
    python -m agent --category ecommerce --site-model claude-code --task "Purchase an Item"
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .browser import Browser, screens_differ, serve_directory
from .model import ACTIONS, Decision, Model, ModelError, StepContext
from .tasks import REPORTS_DIR, Site, Task

LOG_ACTION_NAMES = {"click": "click", "type": "input", "key": "key", "scroll": "scroll", "back": "back"}
MAX_REJECTED_IN_A_ROW = 3


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _describe(decision: Decision) -> str:
    """One history line, in the model's own terms (no URLs or harness measurements)."""
    a = decision.action
    target = f" {decision.target}" if decision.target else ""
    if a == "click":
        what = f"clicked{target} at ({decision.x}, {decision.y})"
    elif a == "type":
        what = f"typed \"{decision.text}\"" + (f" into{target}" if target else "")
    elif a == "key":
        what = f"pressed {decision.text}"
    elif a == "scroll":
        what = f"scrolled {decision.direction}" + (f" in{target}" if target else "")
    else:
        what = "went back"
    return what + (f" ({decision.reasoning})" if decision.reasoning else "")


@dataclass
class RunResult:
    log: dict[str, Any]
    log_path: Path
    screenshots_dir: Path


def default_run_id(task: Task) -> str:
    return f"{task.slug}_{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def apply_setup(browser: Browser, task: Task, site: Site) -> None:
    steps = task.setup_for(site.model)
    if not steps:
        return
    for step in steps:
        (kind, value), = step.items()
        if kind == "local_storage":
            browser.set_local_storage(value)
        elif kind == "script":
            browser.run_script(value)
    browser.reload()
    browser.take_notices()  # setup side effects are not the model's to see


def run_task(
    task: Task,
    site: Site,
    model: Model,
    *,
    out_dir: str | Path | None = None,
    run_id: str | None = None,
    max_steps: int | None = None,
    headless: bool = True,
    browser: Browser | None = None,
    verbose: bool = False,
) -> RunResult:
    """Run one task on one site and write the step log + screenshots.

    Returns the log even when the run ends early (give up, step limit, model
    error); `outcome` says which. Pass `browser` to reuse an already started one;
    it gets a fresh context, so nothing carries over from an earlier run.
    """
    max_steps = max_steps or task.max_steps
    run_id = run_id or default_run_id(task)
    out_dir = Path(out_dir) if out_dir else REPORTS_DIR / site.category / site.model
    shots_dir = out_dir / f"{run_id}_screenshots"
    shots_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / f"{run_id}.json"

    own_browser = browser is None
    browser = browser or Browser(headless=headless)

    log: dict[str, Any] = {
        "session_id": run_id,
        "site": site.label,
        "task": task.name,
        "task_completed": False,
        "category": site.category,
        "model": site.model,
        "agent_model": model.name,
        "instruction": task.instruction,
        "viewport": list(browser.viewport),
        "max_steps": max_steps,
        "started_at": _now_iso(),
        "outcome": None,
        "final_message": None,
        "initial_observation": None,
        "measurements": [],
    }
    measurements: list[dict[str, Any]] = log["measurements"]

    def say(msg: str) -> None:
        if verbose:
            print(msg, flush=True)

    with serve_directory(site.root) as base_url:
        if own_browser:
            browser.start()
        else:
            browser.reset()
        try:
            browser.open(f"{base_url}/{site.entry}")
            apply_setup(browser, task, site)
            browser.take_notices()

            screen = browser.screenshot()
            page = browser.current_page()
            screen_id = 0
            scroll_total = 0
            history: list[str] = []
            feedback: str | None = None
            rejected_in_a_row = 0
            calls = 0

            while True:
                step = len(measurements) + 1
                if step > max_steps:
                    log["outcome"] = "max_steps"
                    break
                calls += 1
                if calls > max_steps * 2:
                    log["outcome"] = "error"
                    log["final_message"] = "too many unusable model answers"
                    break

                ctx = StepContext(
                    task_instruction=task.instruction,
                    done_when=task.done_when,
                    step=step,
                    max_steps=max_steps,
                    history=list(history),
                    screenshot_png=screen,
                    viewport=browser.viewport,
                    feedback=feedback,
                )
                started = time.monotonic()
                try:
                    decision = model.decide(ctx)
                except ModelError as e:
                    log["outcome"] = "error"
                    log["final_message"] = f"model error: {e}"
                    say(f"  model error: {e}")
                    break
                model_seconds = round(time.monotonic() - started, 2)

                # The observation describes the current screen = the result of the last action.
                observation = {
                    "error_message": decision.screen_error,
                    "target_found": decision.target_visible,
                }
                if measurements:
                    measurements[-1].update(observation)
                else:
                    log["initial_observation"] = observation

                if decision.action in ("done", "give_up"):
                    log["outcome"] = decision.action
                    log["task_completed"] = decision.action == "done"
                    log["final_message"] = decision.reasoning or None
                    say(f"  {decision.action}: {decision.reasoning}")
                    break

                problems = decision.problems(browser.viewport)
                if problems:
                    rejected_in_a_row += 1
                    feedback = "; ".join(problems)
                    say(f"  rejected: {feedback}")
                    if rejected_in_a_row >= MAX_REJECTED_IN_A_ROW:
                        log["outcome"] = "error"
                        log["final_message"] = f"{rejected_in_a_row} unusable answers in a row: {feedback}"
                        break
                    continue
                rejected_in_a_row = 0
                feedback = None

                shot_name = f"step_{step:02d}.png"
                (shots_dir / shot_name).write_bytes(screen)
                sig_before = f"{page}|{screen_id}"
                offset_before = browser.scroll_offset()
                timestamp = _now_iso()

                if decision.action == "click":
                    result = browser.click(decision.x, decision.y)
                elif decision.action == "type":
                    result = browser.type_text(decision.text)
                elif decision.action == "key":
                    result = browser.press_key(decision.text)
                elif decision.action == "scroll":
                    result = browser.scroll(decision.direction, decision.x, decision.y)
                else:
                    result = browser.back()

                new_screen = browser.screenshot()
                new_page = browser.current_page()
                if new_page != page or screens_differ(screen, new_screen):
                    screen_id += 1
                if decision.action == "scroll":
                    scroll_total += abs(browser.scroll_offset() - offset_before)

                measurement = {
                    "n": step,
                    "action": LOG_ACTION_NAMES[decision.action],
                    "coords": [decision.x, decision.y] if decision.action == "click" else None,
                    "target": decision.target,
                    "input_value": decision.text if decision.action in ("type", "key") else None,
                    "reasoning": decision.reasoning,
                    "screenshot": f"{shots_dir.name}/{shot_name}",
                    "sig_before": sig_before,
                    "sig_after": f"{new_page}|{screen_id}",
                    "state_changed": sig_before != f"{new_page}|{screen_id}",
                    "scroll_total": scroll_total,
                    "timestamp": timestamp,
                    "model_seconds": model_seconds,
                    "error_message": None,
                    "target_found": None,
                }
                if result.notices:
                    measurement["notices"] = result.notices
                if result.error:
                    measurement["action_error"] = result.error
                measurements.append(measurement)
                say(f"  {step:>2}. {_describe(decision)}"
                    + ("" if measurement["state_changed"] else "  [no visible change]"))

                history.append(f"{step}. {_describe(decision)}")
                history += [f"   Browser: {notice}" for notice in result.notices]
                screen, page = new_screen, new_page

            (shots_dir / "final.png").write_bytes(screen)
        finally:
            if own_browser:
                browser.close()

    log["finished_at"] = _now_iso()
    log["steps_taken"] = len(measurements)
    usage = getattr(model, "usage", None)
    if usage:
        log["usage"] = dict(usage)
    log_path.write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    return RunResult(log=log, log_path=log_path, screenshots_dir=shots_dir)


assert set(LOG_ACTION_NAMES) | {"done", "give_up"} == set(ACTIONS)
