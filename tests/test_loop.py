"""The agent loop end to end on the fixture site, driven by a scripted model.

The script walks into one of each defect on purpose, so these tests check that
the step log the loop writes is what Jay's detectors need to find them.
"""

import json

import pytest

from agent.loop import run_task
from agent.model import Decision, ModelError, ScriptedModel
from agent.tasks import Site, Task
from defect_detector import dead_end, discoverability, inefficient_path, unclear_interaction, unhelpful_error


def site_for(fixture_site):
    return Site(category="ecommerce", model="claude-code", root=fixture_site, entry="index.html")


def task(**kw):
    base = dict(name="Change Size of an Item Already in Bag", category="ecommerce",
                instruction="Do the fixture things.", done_when="Found me is visible.", max_steps=30)
    base.update(kw)
    return Task(**base)


def obs(err="", visible=True):
    return {"screen_error": err or None, "target_visible": visible}


def click(x, y, target, **o):
    return Decision("click", x=x, y=y, target=target, reasoning=f"click {target}", **o)


SCRIPT = [
    click(100, 100, "Works button", **obs()),                       # 1 changes the screen
    click(100, 200, "Dead button", **obs()),                        # 2 dead
    click(102, 203, "Dead button", **obs()),                        # 3 dead
    click(99, 198, "Dead button", **obs()),                         # 4 dead
    click(100, 300, "Submit button", **obs()),                      # 5 -> "Invalid input."
    click(101, 301, "Submit button", **obs("Invalid input.")),      # 6 -> same error, no change
    click(400, 300, "Agree checkbox", **obs("Invalid input.")),     # 7 the fix the error never mentioned
    click(100, 300, "Submit button", **obs("Invalid input.")),      # 8 -> "Saved!"
    click(100, 400, "Details link", **obs()),                       # 9 -> page2.html
    Decision("back", reasoning="wrong page", **obs(visible=False)),  # 10 straight back
    Decision("scroll", direction="down", **obs(visible=False)),      # 11
    Decision("scroll", direction="down", **obs(visible=False)),      # 12
    Decision("scroll", direction="down", **obs(visible=False)),      # 13
    Decision("scroll", direction="down", **obs(visible=False)),      # 14 -> "Found me" in view
    Decision("done", reasoning="Found me is on screen", **obs(visible=True)),
]


@pytest.fixture(scope="module")
def scripted_run(tmp_path_factory, browser):
    from tests.conftest import FIXTURE_SITE
    out = tmp_path_factory.mktemp("run")
    model = ScriptedModel(SCRIPT)
    result = run_task(task(), site_for(FIXTURE_SITE), model, out_dir=out, run_id="fixture_run", browser=browser)
    return result, model


def test_log_written_with_identifiers(scripted_run):
    result, _ = scripted_run
    log = json.loads(result.log_path.read_text())
    assert log == result.log
    assert log["site"] == "Ecommerce-Claude"
    assert log["category"] == "ecommerce" and log["model"] == "claude-code"
    assert log["task"] == "Change Size of an Item Already in Bag"
    assert log["agent_model"] == "scripted"
    assert log["outcome"] == "done" and log["task_completed"] is True
    assert log["final_message"] == "Found me is on screen"
    assert log["steps_taken"] == 14 == len(log["measurements"])


def test_every_measurement_has_detector_fields(scripted_run):
    log = scripted_run[0].log
    for i, m in enumerate(log["measurements"], 1):
        assert m["n"] == i
        for key in ("action", "coords", "sig_before", "sig_after", "scroll_total", "timestamp",
                    "error_message", "target_found", "screenshot", "reasoning", "target"):
            assert key in m, (i, key)
        assert m["timestamp"].endswith("Z")


def test_screenshots_saved_per_step(scripted_run):
    result, _ = scripted_run
    for m in result.log["measurements"]:
        assert (result.log_path.parent / m["screenshot"]).is_file()
    assert (result.screenshots_dir / "step_01.png").is_file()
    assert (result.screenshots_dir / "final.png").is_file()


def test_signatures_chain_and_track_visible_change(scripted_run):
    ms = scripted_run[0].log["measurements"]
    for prev, cur in zip(ms, ms[1:]):
        assert cur["sig_before"] == prev["sig_after"]
    changed = {m["n"]: m["state_changed"] for m in ms}
    assert changed[1] is True
    assert [changed[n] for n in (2, 3, 4)] == [False, False, False]
    assert changed[5] is True and changed[6] is False
    assert changed[7] is True and changed[8] is True
    assert ms[8]["sig_after"].startswith("/page2.html|")
    assert ms[9]["sig_after"].startswith("/|")


def test_observations_attach_to_the_action_they_describe(scripted_run):
    ms = {m["n"]: m for m in scripted_run[0].log["measurements"]}
    assert scripted_run[0].log["initial_observation"] == {"error_message": None, "target_found": True}
    assert ms[4]["error_message"] is None
    assert ms[5]["error_message"] == "Invalid input."   # reported on the next screenshot
    assert ms[6]["error_message"] == "Invalid input."
    assert ms[8]["error_message"] is None
    assert [ms[n]["target_found"] for n in (11, 12, 13, 14)] == [False, False, False, True]


def test_scroll_total_is_cumulative(scripted_run):
    ms = {m["n"]: m for m in scripted_run[0].log["measurements"]}
    assert ms[10]["scroll_total"] == 0
    assert [ms[n]["scroll_total"] for n in (11, 12, 13, 14)] == [600, 1200, 1800, 2400]


def test_actions_use_detector_names(scripted_run):
    ms = scripted_run[0].log["measurements"]
    assert {m["action"] for m in ms} == {"click", "back", "scroll"}
    assert ms[0]["coords"] == [100, 100] and ms[10]["coords"] is None


# --- the detectors find what the script walked into --------------------------------

def test_dead_end_detected(scripted_run):
    flags = dead_end.detect_dead_ends(scripted_run[0].log)
    assert [f["steps"] for f in flags] == [[2, 3, 4]]


def test_unhelpful_error_detected(scripted_run):
    flags = unhelpful_error.detect_unhelpful_errors(scripted_run[0].log)
    assert [f["steps"] for f in flags] == [[5, 6]]
    assert flags[0]["metrics"]["error_message"] == "Invalid input."


def test_unclear_interaction_detected(scripted_run):
    flags = unclear_interaction.detect_unclear_interactions(scripted_run[0].log)
    assert [f["steps"] for f in flags] == [[9, 10]]
    assert flags[0]["metrics"]["destination_page"] == "/page2.html"


def test_discoverability_detected(scripted_run):
    flags = discoverability.detect_discoverability_problems(scripted_run[0].log)
    assert [f["steps"] for f in flags] == [[11, 12, 13, 14]]
    assert flags[0]["metrics"]["scroll_distance_px"] == 2400


def test_inefficient_path_detected(scripted_run):
    baselines = inefficient_path.load_baselines(inefficient_path.DEFAULT_BASELINES_PATH)
    flags, comparison = inefficient_path.detect_inefficient_path(scripted_run[0].log, baselines)
    assert comparison["status"] == "compared"
    assert comparison["baseline_clicks"] == 5 and comparison["observed_clicks"] == 9
    assert len(flags) == 1


# --- the model only ever saw screenshots and its own notes -----------------------------

def test_model_saw_only_screenshots_and_its_own_history(scripted_run):
    _, model = scripted_run
    assert len(model.seen) == len(SCRIPT)
    for ctx in model.seen:
        assert ctx.screenshot_png[:8] == b"\x89PNG\r\n\x1a\n"
        text = " ".join(ctx.history) + ctx.task_instruction + (ctx.done_when or "")
        for leak in ("http", "127.0.0.1", ".html", "<", "#works", "page2"):
            assert leak not in text, leak
    assert model.seen[3].history[1].startswith("2. clicked Dead button at (100, 200)")


# --- other ways a run ends --------------------------------------------------------------

def run(fixture_site, browser, tmp_path, script, **task_kw):
    model = ScriptedModel(script)
    return run_task(task(**task_kw), site_for(fixture_site), model, out_dir=tmp_path,
                    run_id="r", browser=browser), model


def test_give_up(fixture_site, browser, tmp_path):
    result, _ = run(fixture_site, browser, tmp_path, [Decision("give_up", reasoning="no way")])
    assert result.log["outcome"] == "give_up" and result.log["task_completed"] is False
    assert result.log["measurements"] == []
    assert (result.screenshots_dir / "final.png").is_file()


def test_step_limit(fixture_site, browser, tmp_path):
    script = [Decision("scroll", direction="down")] * 10
    result, _ = run(fixture_site, browser, tmp_path, script, max_steps=3)
    assert result.log["outcome"] == "max_steps" and len(result.log["measurements"]) == 3


def test_unusable_answer_is_sent_back_and_not_logged(fixture_site, browser, tmp_path):
    script = [click(5000, 10, "nothing"), click(100, 100, "Works button"), Decision("done")]
    result, model = run(fixture_site, browser, tmp_path, script)
    assert len(result.log["measurements"]) == 1
    assert "outside" in model.seen[1].feedback
    assert model.seen[2].feedback is None


def test_repeated_unusable_answers_end_the_run(fixture_site, browser, tmp_path):
    result, _ = run(fixture_site, browser, tmp_path, [Decision("click")] * 5)
    assert result.log["outcome"] == "error" and "unusable" in result.log["final_message"]


def test_model_error_ends_the_run_and_still_writes_log(fixture_site, browser, tmp_path):
    def boom(ctx):
        raise ModelError("refused")
    result, _ = run(fixture_site, browser, tmp_path, boom)
    assert result.log["outcome"] == "error" and "refused" in result.log["final_message"]
    assert result.log_path.is_file()


def test_browser_notices_reach_history_and_log(fixture_site, browser, tmp_path):
    script = [click(300, 200, "Export link"), Decision("done")]
    result, model = run(fixture_site, browser, tmp_path, script)
    assert any("report.csv" in n for n in result.log["measurements"][0]["notices"])
    assert any("report.csv" in line for line in model.seen[1].history)


def test_setup_runs_before_first_screenshot(fixture_site, browser, tmp_path):
    def check(ctx):
        return Decision("done")
    t_kw = {"setup": {"claude-code": [{"local_storage": {"seed": "planted"}}]}}
    result, _ = run(fixture_site, browser, tmp_path, check, **t_kw)
    assert browser.page.inner_text("#seed") == "Seed: planted"
