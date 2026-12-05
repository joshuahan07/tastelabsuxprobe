"""Affordance probe (experimental, off unless run_test.py --probe).

Most "looks clickable but does nothing" defects sit off the task path, so a
task run never touches them and no detector can see them. After a task
completes, this asks the model which elements on the final screenshot look
interactive but were not part of the task, clicks each one, and logs the
result as an action of type "probe".

The model still sees only screenshots. The harness decides whether anything
changed (URL, page fingerprint, visible pixels), never the model.

Probes are planned on one screen. After a click that changed something, the
harness reloads the URL the plan was made on. If the reloaded screen differs
from the planned one (a modal that does not survive a reload, for example),
the remaining probes are re-planned on whatever is showing now.
"""

import time

from agent.browser import state_changed
from agent.models import probe_candidates

MAX_PROBES = 5
MAX_PLANS = 3          # planning calls, including re-plans after a probe that couldn't be undone
SAME_SPOT_PX = 24      # a candidate this close to an earlier probe counts as the same element


def _now_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _prompt(agent, task_labels, probed, want):
    lines = [f"The visitor's task was: {agent.task['task']}",
             "They already clicked or typed into: " + ("; ".join(task_labels) or "nothing")]
    if probed:
        lines.append("Already checked, do not list again: " + "; ".join(probed))
    lines.append(f"List up to {want} elements on this screen that look clickable and were not part of the task.")
    return "\n".join(lines)


def _near(a, b):
    return abs(a[0] - b[0]) <= SAME_SPOT_PX and abs(a[1] - b[1]) <= SAME_SPOT_PX


def run_probe(agent, browser):
    """Probe the current screen. Appends "probe" steps to agent.steps and fills agent.run["probe"]."""
    from agent.loop import VISUAL_CHANGE_MIN, _path_of, _visual_change

    record = {"max_probes": MAX_PROBES, "plans": [], "probed": 0, "stopped": None}
    agent.run["probe"] = record
    task_labels = [s["target"] for s in agent.steps if s.get("target")]
    probed_labels, probed_points = [], []
    queue = []
    home = browser.screenshot()           # the screen the current plan was made on
    home_url = browser.url
    home_fp, _ = browser.settled_fingerprint()

    while record["probed"] < MAX_PROBES:
        if not queue:
            if len(record["plans"]) >= MAX_PLANS:
                record["stopped"] = "planning limit reached"
                break
            want = MAX_PROBES - record["probed"]
            candidates, usage, key = probe_candidates(agent.model, _prompt(agent, task_labels, probed_labels, want), home)
            agent.usage["requests"] += 1
            for k in ("input_tokens", "output_tokens"):
                agent.usage[k] += usage.get(k, 0)
            if key and key not in agent.api_keys_used:
                agent.api_keys_used.append(key)
            fresh = [c for c in candidates
                     if c["clicked_label"] not in probed_labels
                     and not any(_near(c["coordinate"], p) for p in probed_points)][:want]
            record["plans"].append({"url": browser.url, "candidates": candidates, "used": len(fresh)})
            queue = fresh
            if not queue:
                record["stopped"] = "model listed no new candidates"
                break

        cand = queue.pop(0)
        before_shot = browser.screenshot()
        fp_before, self_changing = browser.settled_fingerprint()
        url_before = browser.url
        info, error = {}, None
        try:
            info = browser.execute("left_click", {"coordinate": cand["coordinate"]})
        except Exception as exc:
            error = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}"
        fp_after, url_after = browser.fingerprint(), browser.url
        after = browser.screenshot()
        n = len(agent.steps) + 1
        after_path = agent._save_shot(after, f"step_{n:02d}.png")
        ratio = _visual_change(before_shot.png, after.png)
        changed_state = state_changed(fp_before, fp_after, self_changing) or bool(info.get("downloads"))
        vp = info.get("viewport_coordinates") or list(browser.to_viewport(cand["coordinate"]))

        step = {
            "step": n,
            "timestamp": round(time.monotonic() - agent.t0, 2),
            "timestamp_iso": _now_iso(),
            "model_turn": None,
            "action": "probe",
            "raw_action": "left_click",
            "raw_args": {"coordinate": cand["coordinate"]},
            "coordinates": [int(vp[0]), int(vp[1])],
            "model_coordinates": cand["model_coordinates"],
            "target": cand["clicked_label"],
            "input_value": None,
            "url_before": url_before,
            "url_after": url_after,
            "page_before": _path_of(url_before),
            "page_after": _path_of(url_after),
            "fingerprint_before": fp_before,
            "fingerprint_after": fp_after,
            "state_changed": changed_state,
            "page_self_changing": self_changing,
            "visual_change_ratio": round(ratio, 4),
            "visual_changed": ratio >= VISUAL_CHANGE_MIN,
            "native_select": info.get("native_select"),
            "downloads": info.get("downloads"),
            "scroll_distance": None,
            "scroll_window_delta_px": None,
            "cumulative_scroll_distance": agent.steps[-1]["cumulative_scroll_distance"] if agent.steps else 0,
            "screenshot_path": None,
            "screenshot_after_path": after_path,
            "error_message": None,
            "target_found": None,
            "target_found_after": None,
            "model_reasoning": cand["why"],
            "api_key": None,
            "harness_error": error,
            "probe": {
                "why_it_looks_clickable": cand["why"],
                "url_changed": url_after != url_before,
                "page_changed": changed_state,
                "visibly_changed": ratio >= VISUAL_CHANGE_MIN,
                "responded": url_after != url_before or changed_state or ratio >= VISUAL_CHANGE_MIN,
            },
        }
        agent.steps.append(step)
        record["probed"] += 1
        probed_labels.append(cand["clicked_label"] or f"element at {step['coordinates']}")
        probed_points.append(cand["coordinate"])

        # Get back to the screen the plan was made on before the next probe.
        if not step["probe"]["responded"]:
            continue
        # Escape can't undo a toggle or a filter, so reload. This is the harness
        # resetting between probes, not something a visitor would do.
        undo = "reload"
        try:
            browser.goto(home_url)   # a #hash-only change doesn't reload, so reload too
            browser.page.reload(wait_until="domcontentloaded", timeout=30000)
            browser.wait_for_settle()
        except Exception as exc:
            undo = f"reload failed: {type(exc).__name__}"
        now = browser.screenshot()
        now_fp, now_self = browser.settled_fingerprint()
        # Pixels alone miss small changes that still shift the layout (a panel opening
        # pushes everything below it down), so the page fingerprint must match too.
        restored = (browser.url == home_url and not state_changed(home_fp, now_fp, now_self)
                    and _visual_change(home.png, now.png) < VISUAL_CHANGE_MIN)
        step["probe"].update(undo=undo, restored=restored)
        if not restored:
            # Coordinates in the queue were for the old screen; plan again on this one.
            queue, home, home_url, home_fp = [], now, browser.url, now_fp

    if record["stopped"] is None:
        record["stopped"] = "probe cap reached" if record["probed"] >= MAX_PROBES else "queue empty"
    record["dead"] = [s["target"] for s in agent.steps if s["action"] == "probe" and not s["probe"]["responded"]]
    record["responded"] = [s["target"] for s in agent.steps if s["action"] == "probe" and s["probe"]["responded"]]
