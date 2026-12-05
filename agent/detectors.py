"""Run-time detectors used inside the agent loop.

These are deterministic and look only at the step log. Post-run UX defect
detection lives in defect_detector/.
"""

# Coordinates within this many pixels count as "the same place".
SAME_SPOT_PX = 24
# Identical no-effect actions in a row before the model is warned, then stopped.
WARN_AFTER_REPEATS = 3
STOP_AFTER_REPEATS = 5
# Any actions in a row that change nothing before the run is stopped.
STOP_AFTER_NO_CHANGE = 8
# Window for detecting oscillation between the same few page states.
OSCILLATION_WINDOW = 8


def _same_action(a, b):
    if a["raw_action"] != b["raw_action"] or a["page_before"] != b["page_before"]:
        return False
    ca, cb = a.get("coordinates"), b.get("coordinates")
    if ca is None or cb is None:
        return ca == cb and a.get("input_value") == b.get("input_value")
    return abs(ca[0] - cb[0]) <= SAME_SPOT_PX and abs(ca[1] - cb[1]) <= SAME_SPOT_PX


def _no_effect(step):
    return not step["state_changed"] and not step.get("visual_changed", True)


class StuckDetector:
    """Spots an agent that keeps repeating itself.

    check() returns (level, reason) where level is None, "warn" or "stop".
    """

    def check(self, steps):
        if not steps:
            return None, None
        last = steps[-1]

        repeats = 0
        for step in reversed(steps):
            if _same_action(step, last) and _no_effect(step):
                repeats += 1
            else:
                break
        if repeats >= STOP_AFTER_REPEATS:
            return "stop", f"repeated the same {last['raw_action']} {repeats} times with no visible effect"
        if repeats >= WARN_AFTER_REPEATS:
            return "warn", (f"Your last {repeats} actions were the same {last['raw_action']} "
                            "and nothing on the page changed. Try a different approach.")

        no_change = 0
        for step in reversed(steps):
            if _no_effect(step):
                no_change += 1
            else:
                break
        if no_change >= STOP_AFTER_NO_CHANGE:
            return "stop", f"{no_change} actions in a row produced no visible change"

        recent = steps[-OSCILLATION_WINDOW:]
        if len(recent) == OSCILLATION_WINDOW:
            states = {(s["fingerprint_after"]["url"], s["fingerprint_after"]["content_length"]) for s in recent}
            if len(states) <= 2 and all(s["state_changed"] for s in recent):
                return "warn", ("You have been going back and forth between the same two pages. "
                                "Step back and try a different route.")
        return None, None
