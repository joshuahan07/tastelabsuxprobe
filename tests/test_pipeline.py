"""The whole pipeline: tasks -> agent loop -> step log -> detectors -> report -> summary.

Uses a scripted model (no API key needed). The first test runs on the fixture
site; the second runs every real site in sites/ once, to catch sites the
harness can't load or measure.
"""

import json
import shutil

import pytest

from agent.model import Decision, ScriptedModel
from agent.tasks import CATEGORIES, SITE_MODELS, find_site
from runner.run_analysis import rebuild_reports, run_pipeline
from tests.test_loop import SCRIPT


def test_pipeline_on_fixture_site(tmp_path, fixture_site, browser):
    sites = tmp_path / "sites" / "ecommerce" / "claude-code"
    shutil.copytree(fixture_site, sites)
    tasks = tmp_path / "tasks" / "ecommerce"
    tasks.mkdir(parents=True)
    (tasks / "change-size.yaml").write_text(
        "name: Change Size of an Item Already in Bag\ncategory: ecommerce\n"
        "instruction: Do the fixture things.\nmax_steps: 30\n")
    for cat in CATEGORIES:
        (tmp_path / "tasks" / cat).mkdir(exist_ok=True)

    summaries = run_pipeline(
        model_factory=lambda site, task: ScriptedModel(SCRIPT),
        category="ecommerce", site_model="claude-code",
        reports_dir=tmp_path / "reports", findings_dir=tmp_path / "findings",
        sites_dir=tmp_path / "sites", tasks_dir=tmp_path / "tasks", browser=browser, verbose=False,
    )
    assert len(summaries) == 1
    s = summaries[0]
    assert s.outcome == "done" and s.clicks == 9 and s.baseline_clicks == 5
    assert s.findings == {"dead_end": 1, "discoverability_failure": 1, "unclear_interaction": 1,
                          "unhelpful_error": 1, "inefficient_path": 1}

    report = (tmp_path / "findings" / "ecommerce" / "claude-code" /
              "change-size-of-an-item-already-in-bag.md").read_text()
    assert "**5 UX problems**" in report
    assert "the Dead button 3 times in a row" in report
    # screenshot links resolve relative to the report
    import re
    links = re.findall(r"!\[Step \d+\]\(([^)]+)\)", report)
    assert len(links) == 4
    report_dir = tmp_path / "findings" / "ecommerce" / "claude-code"
    for link in links:
        assert (report_dir / link).resolve().is_file(), link

    summary = (tmp_path / "findings" / "summary.md").read_text()
    assert "| ecommerce | claude-code | Change Size of an Item Already in Bag | done | 14 | 9 (5) |" in summary

    # --report-only rebuilds the same report from the saved log
    rebuilt = rebuild_reports(tmp_path / "reports", tmp_path / "findings")
    assert [r.findings for r in rebuilt] == [s.findings]


REAL_SITES = [(c, m) for c in CATEGORIES for m in SITE_MODELS
              if not (c == "small-business" and m == "antigravity")]


def scroll_and_peek(ctx):
    """Scroll down twice, back up once, then stop: touches every site without needing coordinates."""
    plan = [Decision("scroll", direction="down", screen_error=None, target_visible=False),
            Decision("scroll", direction="down", screen_error=None, target_visible=False),
            Decision("scroll", direction="up", screen_error=None, target_visible=True),
            Decision("give_up", reasoning="smoke test")]
    return plan[ctx.step - 1] if ctx.step <= len(plan) else plan[-1]


@pytest.mark.parametrize("category, model", REAL_SITES, ids=[f"{c}/{m}" for c, m in REAL_SITES])
def test_pipeline_on_real_site(tmp_path, category, model, browser):
    find_site(category, model)  # exists
    summaries = run_pipeline(
        model_factory=lambda site, task: ScriptedModel(scroll_and_peek),
        category=category, site_model=model, task=None,
        reports_dir=tmp_path / "reports", findings_dir=tmp_path / "findings", verbose=False,
        max_steps=5, browser=browser,
    )
    assert len(summaries) == 3  # every task of the category, including its setup
    scrolled = []
    for s in summaries:
        assert s.outcome == "give_up", f"{s.task}: {s.note}"
        assert s.steps == 3 and s.report_path.is_file()
        log = json.loads(s.log_path.read_text())
        totals = [m["scroll_total"] for m in log["measurements"]]
        assert totals == sorted(totals)
        assert all(m["sig_before"].startswith("/") for m in log["measurements"])
        scrolled.append(totals[1] > 0)
    # Some start states fit on one screen (e.g. an empty to-do list), but every
    # site has at least one task where scrolling must register.
    assert any(scrolled), f"{category}/{model}: scrolling was never measured"
