"""Task files and site lookup."""

import pytest

from agent.tasks import (
    CATEGORIES, SITE_MODELS, TaskError, csv_site_label, find_site, find_task, load_tasks, parse_task,
)
from report_builder.baselines import find_baseline, load_baselines


def test_twelve_tasks_three_per_category():
    tasks = load_tasks()
    assert len(tasks) == 12
    for cat in CATEGORIES:
        assert len([t for t in tasks if t.category == cat]) == 3


def test_every_task_matches_a_human_baseline_for_every_site():
    baselines = load_baselines()
    for task in load_tasks():
        for model in SITE_MODELS:
            assert find_baseline(baselines, category=task.category, model=model, task=task.name), \
                f"{task.name} / {model} has no row in baselines.csv"


def test_csv_site_labels_match_detector_lookup():
    from defect_detector.inefficient_path import DEFAULT_BASELINES_PATH, load_baselines as jay_load
    keys = jay_load(DEFAULT_BASELINES_PATH)
    for task in load_tasks():
        for model in SITE_MODELS:
            assert (csv_site_label(task.category, model), task.name) in keys


def test_bag_tasks_seed_every_ecommerce_site():
    for slug in ("remove-item-from-bag", "change-size-of-an-item-already-in-bag"):
        task = find_task("ecommerce", slug)
        assert set(task.setup) == set(SITE_MODELS)


def test_find_task_by_name_or_slug():
    assert find_task("dashboard", "Export report").slug == "export-report"
    assert find_task("dashboard", "export-report").name == "Export report"
    with pytest.raises(TaskError):
        find_task("dashboard", "nope")


def test_find_site_entry_points():
    assert find_site("ecommerce", "claude-code").entry == "index.html"
    assert find_site("ecommerce", "codex-astra").entry == "dist/index.html"
    with pytest.raises(FileNotFoundError):
        find_site("small-business", "antigravity")  # folder is empty in the repo


@pytest.mark.parametrize("data, message", [
    ({"category": "ecommerce", "instruction": "x"}, "'name'"),
    ({"name": "x", "category": "shoes", "instruction": "x"}, "unknown category"),
    ({"name": "x", "category": "ecommerce"}, "'instruction'"),
    ({"name": "x", "category": "ecommerce", "instruction": "x", "max_steps": 0}, "max_steps"),
    ({"name": "x", "category": "ecommerce", "instruction": "x", "setup": {"gpt": []}}, "unknown site model"),
    ({"name": "x", "category": "ecommerce", "instruction": "x",
      "setup": {"claude-code": [{"click": "Buy"}]}}, "must be one of"),
])
def test_parse_task_errors(data, message):
    with pytest.raises(TaskError, match=message):
        parse_task(data)


def test_instruction_whitespace_is_normalized():
    t = parse_task({"name": "x", "category": "dashboard", "instruction": "a\n  b\n"})
    assert t.instruction == "a b" and t.max_steps == 25
