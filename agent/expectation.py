"""Expectation check (experimental, off unless run_test.py --expect).

A task can be completed on a site that still fell short: a checkout that never asked for
payment, a form that took a malformed email, a search that returned nothing so the visitor
browsed instead. After a completed task this shows the model the task's step-by-step
success criteria, the step list and the screenshots, and asks where the site fell short.
Each gap is logged as an action of type "expectation_gap".

The model still sees only screenshots and the harness's own step summaries.
"""

from pathlib import Path

MAX_SHOTS = 16


def _pick_shots(steps):
    """Screenshots worth showing: the start, every step that changed the screen, and the end."""
    from agent.loop import REPO_ROOT
    changed = [s for s in steps if s.get("screenshot_after_path") and
               (s["page_after"] != s["page_before"] or s["state_changed"] or s.get("visual_changed"))]
    if len(changed) > MAX_SHOTS - 2:
        # Keep an even spread, always including the last one.
        k = MAX_SHOTS - 2
        changed = [changed[round(i * (len(changed) - 1) / (k - 1))] for i in range(k)]
    picked = []
    if steps and steps[0].get("screenshot_path"):
        picked.append(("Screenshot before step 1 (the start):", steps[0]["screenshot_path"]))
    picked += [(f"Screenshot after step {s['step']}:", s["screenshot_after_path"]) for s in changed]
    last = steps[-1] if steps else None
    if last and last.get("screenshot_after_path") and last not in changed:
        picked.append((f"Screenshot after step {last['step']} (the end):", last["screenshot_after_path"]))
    return [(label, (REPO_ROOT / path).read_bytes()) for label, path in picked]


def run_expectation_check(agent, browser):
    from agent.loop import _describe, _now_iso, criteria_steps
    from agent.models import expectation_review

    criteria = criteria_steps(agent.task)
    record = {"criteria": criteria}
    agent.run["expectation_check"] = record
    if not criteria:
        record["skipped"] = "task has no step-by-step success_criteria"
        return
    task_steps = [s for s in agent.steps if s["action"] not in ("probe", "expectation_gap")]
    lines = [f"Task: {agent.task['task']}", "", "A correct completion looks like this:"]
    lines += [f"{i}. {c}" for i, c in enumerate(criteria, 1)]
    lines += ["", "What the visitor did:"] + [_describe(s) for s in task_steps]
    if agent.run.get("final_message"):
        lines += ["", f"The visitor's final report: {agent.run['final_message']}"]
    shots = _pick_shots(task_steps)
    result, usage, key = expectation_review(agent.model, "\n".join(lines), shots)
    agent.usage["requests"] += 1
    for k in ("input_tokens", "output_tokens"):
        agent.usage[k] += usage.get(k, 0)
    if key and key not in agent.api_keys_used:
        agent.api_keys_used.append(key)
    record.update(verdicts=result.get("criteria", []), screenshots_shown=[l for l, _ in shots],
                  usage=usage)
    if "unparsed" in result:
        record["unparsed"] = result["unparsed"]

    by_step = {s["step"]: s for s in task_steps}
    last = task_steps[-1] if task_steps else {}
    gaps = []
    for g in result.get("gaps", []):
        n = g.get("criterion")
        crit = criteria[n - 1] if isinstance(n, int) and 1 <= n <= len(criteria) else None
        seen = by_step.get(g.get("step"), last)
        gap = {"criterion_number": n, "criterion": crit, "expected": g.get("expected"),
               "observed": g.get("observed"), "noticed_at_step": g.get("step"), "cause": g.get("cause")}
        gaps.append(gap)
        agent.steps.append({
            "step": len(agent.steps) + 1,
            "timestamp_iso": _now_iso(),
            "action": "expectation_gap",
            "raw_action": None, "raw_args": {},
            "coordinates": None,
            "target": crit,
            "input_value": None,
            "url_before": seen.get("url_after"), "url_after": seen.get("url_after"),
            "page_before": seen.get("page_after"), "page_after": seen.get("page_after"),
            "state_changed": False, "visual_changed": False,
            "scroll_distance": None,
            "cumulative_scroll_distance": last.get("cumulative_scroll_distance", 0),
            "screenshot_path": None,
            "screenshot_after_path": seen.get("screenshot_after_path"),
            "error_message": None, "target_found": None, "target_found_after": None,
            "model_reasoning": g.get("observed"),
            "expectation_gap": gap,
        })
    record["gaps"] = gaps
    record["site_gaps"] = sum(1 for g in gaps if g["cause"] == "site")
