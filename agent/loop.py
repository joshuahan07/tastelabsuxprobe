"""The agent loop: screenshot -> model -> action -> log, repeated.

The model receives only screenshots plus a short text summary of its own prior
steps. Never add DOM, HTML, accessibility-tree data, or selectors to anything
sent to the model (see CLAUDE.md, "Core constraint"). Provider-specific code
lives in agent/models.py.
"""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from agent.browser import Browser, state_changed
from agent.detectors import StuckDetector
from agent.models import PROVIDERS, QuotaExhausted, next_turn, ProviderUnavailable

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROVIDER = "gemini"
DEFAULT_EFFORT = "medium"
MAX_STEPS = 50  # a full checkout is ~30 actions (each field is a click and a type)
SUMMARY_STEPS = 12  # prior steps described in full; older ones are counted only

CLICK_ACTIONS = {"left_click", "right_click", "middle_click", "double_click", "triple_click"}
# Actions that happen at a point on the page; others log coordinates as null.
POINTER_ACTIONS = CLICK_ACTIONS | {"mouse_move", "left_click_drag", "scroll", "type"}


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _path_of(url):
    parsed = urlparse(url)
    path = parsed.path or "/"
    return path + (f"?{parsed.query}" if parsed.query else "")


def _slug(text, limit=40):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit] or "task"


def _normalize_action(name, info):
    if info.get("normalized_action"):
        return info["normalized_action"]
    if name in CLICK_ACTIONS:
        return "click"
    if name == "type":
        return "input"
    return name


def _describe(step):
    coord = f" at ({step['coordinates'][0]}, {step['coordinates'][1]})" if step["coordinates"] else ""
    value = f" {json.dumps(step['input_value'])}" if step["input_value"] is not None else ""
    if step["action"] == "scroll":
        value = f" {step['raw_args'].get('scroll_direction')} {step['scroll_distance']}px"
    note = step.get("native_select") or ""
    if step.get("harness_error"):
        effect = f"failed: {step['harness_error']}"
    elif note.startswith("closed"):
        # What a person sees: the list closed and the click did nothing else.
        effect = "only closed the open dropdown list; the click did not reach the page"
    elif note:
        effect = note
    elif step["page_after"] != step["page_before"]:
        effect = f"went to {step['page_after']}"
    elif step["state_changed"] or step["visual_changed"]:
        effect = "page changed"
    else:
        effect = "no visible change"
    # The model's own name for the target, so it remembers what it opened or changed.
    label = f" {json.dumps(step['target'])}" if step.get("target") else ""
    return f"{step['step']}. {step['action']}{label}{coord}{value} -> {effect}"


# ---- detector log format ------------------------------------------------------
# defect_detector/ and report_builder/ read a "measurements" list (see
# report_builder/README.md and defect_detector/sample_log.json). It is built
# from the detailed "steps" list, so old logs can be converted with
# build_measurements() too.

SITE_LABEL_CATEGORY = {"productivity": "WebApp", "ecommerce": "Ecommerce",
                       "small-business": "Business", "dashboard": "Dashboard"}
SITE_LABEL_MODEL = {"claude-code": "Claude", "antigravity": "Gemini", "codex-astra": "Codex"}
# The detectors know four outcomes; the agent's own, more detailed one stays in agent_outcome.
DETECTOR_OUTCOME = {"completed": "done", "gave_up": "give_up", "max_steps": "max_steps",
                    "stuck": "give_up", "left_site": "give_up", "ended_without_verdict": "give_up",
                    "refused": "give_up"}


def criteria_done_when(task):
    c = task.get("success_criteria")
    return c.get("done_when") if isinstance(c, dict) else c


def criteria_steps(task):
    c = task.get("success_criteria")
    return list(c.get("steps") or []) if isinstance(c, dict) else []


def site_label(category, site_model):
    a, b = SITE_LABEL_CATEGORY.get(category), SITE_LABEL_MODEL.get(site_model)
    return f"{a}-{b}" if a and b else None


def build_measurements(run, log_dir):
    """The detectors' view of a run: one measurement per action.

    sig_before/sig_after are "<url path>|<screen id>". The screen id goes up by
    one whenever an action visibly changes the screen (page, pixels, a typed
    value, a download), so equal signatures mean nothing visible happened.
    error_message and target_found describe the screen *after* the action.
    """
    steps = run["steps"]
    out, screen_id, scroll_total = [], 0, 0
    for i, s in enumerate(steps):
        before = f"{s['page_before']}|{screen_id}"
        if s["page_after"] != s["page_before"] or s["state_changed"] or s.get("visual_changed"):
            screen_id += 1
        if s["action"] == "scroll":
            moved = s.get("scroll_window_delta_px") or 0
            # Window scroll is measured; a scroll inside a panel reads 0 there,
            # so count the requested distance when the screen visibly moved.
            scroll_total += moved or (s["scroll_distance"] or 0 if s.get("visual_changed") else 0)
        found = s.get("target_found_after")
        if found is None and "target_found_after" not in s and i + 1 < len(steps):
            found = steps[i + 1].get("target_found")  # logs from before target_found_after existed
        shot = s.get("screenshot_after_path")
        out.append({
            "n": s["step"],
            "action": s["action"],
            "coords": s["coordinates"] if s["action"] in ("click", "probe") else None,
            "target": s.get("target"),
            "input_value": s.get("input_value"),
            "reasoning": s.get("model_reasoning"),
            # Relative to the log file, which sits next to its <run_id>_screenshots folder.
            "screenshot": f"{Path(shot).parent.name}/{Path(shot).name}" if shot else None,
            "sig_before": before,
            "sig_after": f"{s['page_after']}|{screen_id}",
            "state_changed": before != f"{s['page_after']}|{screen_id}",
            "scroll_total": scroll_total,
            "timestamp": s.get("timestamp_iso"),
            "error_message": s.get("error_message"),
            "target_found": found,
            "notices": [f"downloaded {d}" for d in s.get("downloads") or []] or None,
            **({"probe": s["probe"]} if s["action"] == "probe" else {}),
            **({"expectation_gap": s["expectation_gap"]} if s["action"] == "expectation_gap" else {}),
        })
    return out


def detector_fields(run, log_dir):
    """Top-level keys the detectors and baseline lookup read, plus measurements."""
    outcome = run.get("agent_outcome") or run.get("outcome")
    return {
        "session_id": run["run_id"],
        "site": site_label(run["category"], run["model"]),
        "task_completed": outcome == "completed",
        "agent_outcome": outcome,
        "outcome_for_detectors": DETECTOR_OUTCOME.get(outcome, "error"),
        "measurements": build_measurements(run, log_dir),
    }


# Share of the screen that must change for a step to count as visibly changing
# the page. A focus ring or caret blink is well under this; a menu, list,
# toast or new panel is well over it.
VISUAL_CHANGE_MIN = 0.005


def _visual_change(png_a, png_b):
    """Fraction of pixels that differ noticeably between two screenshots."""
    import io
    from PIL import Image, ImageChops
    small = lambda png: Image.open(io.BytesIO(png)).convert("L").resize((320, 180))
    diff = ImageChops.difference(small(png_a), small(png_b))
    changed = sum(diff.point(lambda v: 255 if v > 24 else 0).histogram()[255:])
    return changed / (320 * 180)


class Agent:
    def __init__(self, task, provider=DEFAULT_PROVIDER, model=None, effort=DEFAULT_EFFORT,
                 max_steps=MAX_STEPS, headless=True, post_task=None):
        self.task = task
        # Experimental phases run in order after a completed task (agent.expectation, agent.probe).
        self.post_task = [post_task] if callable(post_task) else list(post_task or [])
        self.provider = provider
        self.model = model or PROVIDERS[provider]["default_model"]
        self.effort = effort
        self.max_steps = max_steps
        self.headless = headless
        self.stuck = StuckDetector()

        started = datetime.now(timezone.utc)
        self.run_id = f"{started.strftime('%Y%m%dT%H%M%SZ')}_{_slug(task['name'])}"
        # The site under test, i.e. which model generated it (claude-code, antigravity, ...).
        self.site_model = task.get("site_model") or "unknown-site"
        self.report_dir = REPO_ROOT / "reports" / task["category"] / self.site_model
        self.shot_dir = self.report_dir / f"{self.run_id}_screenshots"
        self.report_path = self.report_dir / f"{self.run_id}.json"
        self.t0 = time.monotonic()

        self.steps = []
        self.notes = []          # the model's one-line reasoning, by turn
        self.warnings = []       # loop warnings fed back to the model
        self.pending_note = None  # shown on the next turn only
        self.harness_events = []
        self.skipped_actions = []
        self.usage = {"input_tokens": 0, "output_tokens": 0, "requests": 0}
        self.api_keys_used = []
        self.run = {
            "run_id": self.run_id,
            # category / model / task are what report_builder matches against
            # baselines/baselines.csv: "model" is the site's generator, and "task"
            # uses the CSV's wording. The agent's own model is agent_model.
            "category": task["category"],
            "model": self.site_model,
            "task": task.get("baseline_task") or task["name"],
            "site": task["site_url"],
            "task_spec": task,
            "provider": provider,
            "agent_model": self.model,
            "effort": effort if provider == "anthropic" else None,
            "started_at": started.isoformat(timespec="seconds"),
            "coordinate_space": "viewport pixels, integers, origin top-left",
            "steps": self.steps,
        }

    # ---- prompt -----------------------------------------------------------

    def _prompt_text(self, shot):
        t = self.task
        lines = [f"Task: {t['task']}"]
        done_when = criteria_done_when(t)
        if done_when:
            # Only the end state. The step-by-step expectations are for the
            # post-task check; showing them here would steer the run.
            lines.append(f"You are done when: {done_when}")
        if t.get("test_data"):
            lines.append("Test data you may enter: " + json.dumps(t["test_data"]))
        lines.append("")
        if self.steps:
            older = len(self.steps) - SUMMARY_STEPS
            lines.append("Steps so far:")
            if older > 0:
                lines.append(f"({older} earlier steps not shown)")
            lines += [_describe(s) for s in self.steps[-SUMMARY_STEPS:]]
            if self.notes:
                lines.append(f"Your last stated plan: {self.notes[-1]}")
        else:
            lines.append("This is the first step.")
        if self.pending_note:
            lines += ["", f"Note: {self.pending_note}"]
            self.pending_note = None
        lines += ["", f"Current screenshot ({shot.width}x{shot.height}):"]
        return "\n".join(lines)

    # ---- logging ----------------------------------------------------------

    def _save_shot(self, shot, name):
        self.shot_dir.mkdir(parents=True, exist_ok=True)
        path = self.shot_dir / name
        path.write_bytes(shot.png)
        return str(path.relative_to(REPO_ROOT))

    def _write_report(self):
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.run.update(
            finished_at=_now_iso(),
            duration_seconds=round(time.monotonic() - self.t0, 2),
            total_steps=len(self.steps),
            cumulative_scroll_distance=self.steps[-1]["cumulative_scroll_distance"] if self.steps else 0,
            usage=self.usage,
            model_notes=self.notes,
            loop_warnings=self.warnings,
            harness_events=self.harness_events,
            skipped_actions=self.skipped_actions,
            api_keys_used=self.api_keys_used,
        )
        fields = detector_fields(self.run, self.report_dir)
        # "outcome" is the detectors' key; keep the agent's detailed outcome alongside.
        fields["outcome"] = fields.pop("outcome_for_detectors")
        self.run.update(fields)
        self.report_path.write_text(json.dumps(self.run, indent=2))

    def _maybe_dismiss_banner(self, browser):
        what = browser.dismiss_cookie_banner()
        if what:
            self.harness_events.append({"after_step": len(self.steps), "event": "cookie_banner_dismissed",
                                        "detail": what, "url": browser.url, "timestamp": _now_iso()})

    def _record_observation(self, turn):
        """Attach what the model saw on the current screenshot to the step that produced it.

        The screenshot a model judges is the result of the previous step, so a
        visible error message belongs to that step: that is the action that
        triggered it. Errors on the starting page go to the run itself.
        """
        if self.steps:
            # What the model could see after the previous action (detectors read it that way).
            self.steps[-1]["target_found_after"] = turn.found_target
        if not turn.error_message:
            return
        if self.steps:
            if not self.steps[-1]["error_message"]:
                self.steps[-1]["error_message"] = turn.error_message
        else:
            self.run.setdefault("initial_error_message", turn.error_message)

    # ---- main loop --------------------------------------------------------

    def run_task(self):
        browser = Browser(headless=self.headless)
        outcome, final_message = "max_steps", None
        try:
            browser.goto(self.task["site_url"])
            self._maybe_dismiss_banner(browser)
            self.run.update(viewport=list(browser.viewport), screenshot_size=list(browser.sent_size))

            shot = browser.screenshot()
            shot_path = self._save_shot(shot, "step_00.png")
            scroll_total = 0
            turns = 0

            while len(self.steps) < self.max_steps and turns < self.max_steps + 10:
                turns += 1
                try:
                    turn = next_turn(self.provider, self.model, self._prompt_text(shot), shot, self.effort)
                except QuotaExhausted as exc:
                    outcome, final_message = "quota_exhausted", str(exc)
                    break
                except ProviderUnavailable as exc:
                    outcome, final_message = "provider_unavailable", str(exc)
                    break
                self.usage["requests"] += 1
                if turn.api_key and turn.api_key not in self.api_keys_used:
                    self.api_keys_used.append(turn.api_key)
                for k in ("input_tokens", "output_tokens"):
                    self.usage[k] += turn.usage.get(k, 0)
                if turn.reasoning:
                    self.notes.append(turn.reasoning[:300])
                self._record_observation(turn)

                if turn.done:
                    outcome, final_message = turn.outcome, turn.final_message
                    break
                if not turn.actions:
                    self.pending_note = "Your last reply could not be used. Reply with exactly one valid action."
                    self.warnings.append(self.pending_note)
                    continue

                stop_run = None
                for i, act in enumerate(turn.actions):
                    if len(self.steps) >= self.max_steps:
                        self.skipped_actions += [{"turn": turns, "action": a.name, "reason": "max_steps"}
                                                 for a in turn.actions[i:]]
                        break
                    if act.name in ("screenshot", "cursor_position") and len(turn.actions) > 1:
                        continue  # no-op inside a batch; not a user action

                    fp_before, self_changing = browser.settled_fingerprint()
                    url_before = browser.url
                    info, error = {}, None
                    try:
                        info = browser.execute(act.name, act.args)
                    except Exception as exc:  # log it and let the model see it failed
                        error = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}"
                    fp_after, url_after = browser.fingerprint(), browser.url

                    after = browser.screenshot()
                    after_path = self._save_shot(after, f"step_{len(self.steps) + 1:02d}.png")

                    visual_ratio = _visual_change(shot.png, after.png)
                    scroll_px = info.get("scroll_requested_px")
                    scroll_total += scroll_px or 0
                    vp = info.get("viewport_coordinates")
                    input_value = act.args.get("text") if act.name in ("type", "key", "hold_key") else None
                    self.steps.append({
                        "step": len(self.steps) + 1,
                        "timestamp": round(time.monotonic() - self.t0, 2),
                        "timestamp_iso": _now_iso(),
                        "model_turn": turns,
                        "action": _normalize_action(act.name, info),
                        "raw_action": act.name,
                        "raw_args": act.args,
                        # Always integer viewport pixels, whatever the provider's own scale.
                        "coordinates": [int(vp[0]), int(vp[1])] if vp and act.name in POINTER_ACTIONS else None,
                        "model_coordinates": act.model_coordinates,
                        # The model's own name for what it acted on, never a DOM id.
                        "target": act.label,
                        "input_value": input_value,
                        "url_before": url_before,
                        "url_after": url_after,
                        "page_before": _path_of(url_before),
                        "page_after": _path_of(url_after),
                        "fingerprint_before": fp_before,
                        "fingerprint_after": fp_after,
                        # A finished download is a visible effect even though the page is unchanged.
                        "state_changed": state_changed(fp_before, fp_after, self_changing) or bool(info.get("downloads")),
                        "downloads": info.get("downloads"),
                        "page_self_changing": self_changing,
                        "visual_change_ratio": round(visual_ratio, 4),
                        "visual_changed": visual_ratio >= VISUAL_CHANGE_MIN,
                        "native_select": info.get("native_select"),
                        "scroll_distance": scroll_px,
                        "scroll_window_delta_px": info.get("scroll_window_delta_px"),
                        "cumulative_scroll_distance": scroll_total,
                        "screenshot_path": shot_path,
                        "screenshot_after_path": after_path,
                        # Filled from the model's next turn, which judges this step's result.
                        "error_message": None,
                        "target_found": turn.found_target,
                        "model_reasoning": turn.reasoning or None,
                        "api_key": turn.api_key,
                        "harness_error": error,
                    })
                    shot, shot_path = after, after_path

                    if url_after != url_before:
                        self._maybe_dismiss_banner(browser)
                        if self.harness_events and self.harness_events[-1]["after_step"] == len(self.steps):
                            shot = browser.screenshot()
                            shot_path = self._save_shot(shot, f"step_{len(self.steps):02d}_banner_cleared.png")
                    if not self.task.get("allow_offsite") and not browser.same_site(url_after, self.task["site_url"]):
                        stop_run = ("left_site", f"navigated off the task site to {url_after}")
                        break

                    level, reason = self.stuck.check(self.steps)
                    if level == "stop":
                        stop_run = ("stuck", reason)
                        break
                    if level == "warn":
                        self.pending_note = reason
                        if not self.warnings or self.warnings[-1] != reason:
                            self.warnings.append(reason)

                    # Coordinates later in the batch were chosen for the old page.
                    # The exception is a click that focuses a field followed by
                    # typing into it, since focus can change the page markup.
                    nxt = turn.actions[i + 1] if i + 1 < len(turn.actions) else None
                    focus_then_type = (act.name in CLICK_ACTIONS and nxt is not None
                                       and nxt.name == "type" and url_after == url_before)
                    if error or (self.steps[-1]["state_changed"] and not focus_then_type):
                        self.skipped_actions += [{"turn": turns, "action": a.name,
                                                  "reason": "page changed earlier in batch" if not error
                                                  else "earlier action in batch failed"}
                                                 for a in turn.actions[i + 1:]]
                        break

                if stop_run:
                    outcome, final_message = stop_run
                    break

            self.run["outcome"] = outcome
            self.run["final_message"] = final_message
            self.run["final_url"] = browser.url
            self.run["success_check"] = self._check_success(browser.url)
            if outcome == "completed":
                for phase in self.post_task:
                    try:
                        phase(self, browser)
                    except Exception as exc:
                        self.run.setdefault("post_task_errors", []).append(
                            f"{phase.__module__}.{phase.__name__}: {type(exc).__name__}: {exc}")
        except Exception as exc:
            self.run["outcome"] = "error"
            self.run["final_message"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            try:
                self._write_report()
            finally:
                browser.close()
        return self.run

    def _check_success(self, final_url):
        """Deterministic check against the task's optional success_url_contains."""
        needle = self.task.get("success_url_contains")
        if not needle:
            return None
        return {"success_url_contains": needle, "passed": needle in final_url}
