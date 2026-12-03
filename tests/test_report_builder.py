"""report_builder on the detectors' current log format (defect_detector/sample_log.json)."""

import json
from pathlib import Path

import pytest

from report_builder import LogError, analyze, build_report
from report_builder.cli import main as cli_main

SAMPLE = Path(__file__).resolve().parent.parent / "defect_detector" / "sample_log.json"


@pytest.fixture(scope="module")
def report():
    return analyze(SAMPLE)


def test_sample_log_findings(report):
    got = {(f.category, tuple(f.steps), f.severity) for f in report.findings}
    assert got == {
        ("dead_end", (2, 3, 4), "high"),
        ("unclear_interaction", (9, 10), "high"),
        ("unhelpful_error", (12, 13, 14), "high"),
        ("discoverability_failure", (6, 7, 8), "medium"),
        ("inefficient_path", (), "high"),
    }


def test_sample_log_baseline_matched_from_site_label(report):
    # The sample only has site "Ecommerce-Gemini", no category/model keys.
    assert report.baseline_clicks == 3 and report.baseline_source == "baselines.csv"
    assert report.observed_clicks == 14 and report.total_steps == 18
    assert report.warnings == []


def test_findings_sorted_most_severe_first(report):
    ranks = [{"high": 0, "medium": 1, "low": 2}[f.severity] for f in report.findings]
    assert ranks == sorted(ranks)


def test_old_steps_format_is_rejected():
    with pytest.raises(LogError, match="measurements"):
        analyze({"steps": []})


def test_measurement_without_n_is_rejected():
    with pytest.raises(LogError, match="'n'"):
        analyze({"measurements": [{"action": "click"}]})


def test_incomplete_run_skips_inefficient_path_with_warning():
    log = json.loads(SAMPLE.read_text())
    log["task_completed"] = False
    report = analyze(log)
    assert "inefficient_path" not in {f.category for f in report.findings}
    assert any("did not complete" in w for w in report.warnings)


def test_baseline_override(report):
    overridden = analyze(SAMPLE, baseline_clicks=14)
    assert overridden.baseline_source == "override"
    assert "inefficient_path" not in {f.category for f in overridden.findings}


def test_agent_target_names_used_in_summaries():
    log = json.loads(SAMPLE.read_text())
    for m in log["measurements"]:
        if m["n"] in (2, 3, 4):
            m["target"] = "size M label"
    dead = [f for f in analyze(log).findings if f.category == "dead_end"][0]
    assert "“size M label”" in dead.summary


def test_markdown_written_with_screenshots(tmp_path):
    shots = tmp_path / "shots"
    shots.mkdir()
    (shots / "step_04.png").write_bytes(b"png")
    out = tmp_path / "out" / "report.md"
    text = build_report(SAMPLE, out, screenshots_dir=shots)
    assert out.read_text() == text
    assert "![Step 4](../shots/step_04.png)" in text
    assert "## Human baseline" in text and "defect_detector/baselines.csv" in text


def test_cli_json(tmp_path, capsys):
    out = tmp_path / "r.json"
    assert cli_main([str(SAMPLE), "-f", "json", "-o", str(out)]) == 0
    data = json.loads(out.read_text())
    assert len(data["findings"]) == 5


def test_cli_missing_log(tmp_path, capsys):
    assert cli_main([str(tmp_path / "nope.json")]) == 1
    assert "not found" in capsys.readouterr().err
