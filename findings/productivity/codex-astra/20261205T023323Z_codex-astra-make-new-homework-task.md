# codex-astra-make-new-homework-task (codex-astra, agent gemini-3.6-flash)

**Task:** Make New Homework Task · **Site:** WebApp-Codex · **Category:** productivity · **Model:** codex-astra · **Log:** `/Users/joshua_jh/Downloads/tastelabsuxprobe/reports/productivity/codex-astra/20261205T023323Z_codex-astra-make-new-homework-task.json`

## Summary

Over 11 steps the agent used 5 clicks against 2 for a human (2.5×) and ran into **1 UX problem** (1 high).

- **Most serious:** Inefficient path (high) on Whole run. The agent needed 5 clicks to finish the task; a human did it in 2.
- **Types:** Inefficient path

## Human baseline

From `defect_detector/baselines.csv` (WebApp-Codex, "Make New Homework Task").

| | Human | Agent |
|---|---|---|
| Clicks | 2 | 5 |
| Scrolled | 0 | |
| Pages visited | 1 | |
| Went backward | No | |
| Completed | Yes | |

> Extra steps optional

## All findings

| # | Category | Severity | Where |
|---|---|---|---|
| 1 | Inefficient path | High | Whole run |

---

## Inefficient path · High

**Whole run**

The agent needed 5 clicks to finish the task; a human did it in 2. That's 2.5x as many (3 extra).

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | 20261205T023323Z_codex-astra-make-new-homework-task-inefficient_path-001 |
| `category` | inefficient_path |
| `severity` | None |
| `site` | WebApp-Codex |
| `task` | Make New Homework Task |
| `step` | None |
| `steps` | [1, 2, 4, 5, 6] |
| `page` | None |
| `expected` | Task completed in about 2 clicks, as in the human benchmark |
| `observed` | Agent used 5 clicks (2.5x the human benchmark) |
| `evidence` | ['20261205T023323Z_codex-astra-make-new-homework-task_screenshots/step_01.png', '20261205T023323Z_codex-astra-make-new-homework-task_screenshots/step_02.png', '20261205T023323Z_codex-astra-make-new-homework-task_screenshots/step_04.png', '20261205T023323Z_codex-astra-make-new-homework-task_screenshots/step_05.png', '20261205T023323Z_codex-astra-make-new-homework-task_screenshots/step_06.png'] |
| `metrics` | {'clicks': 5, 'total_actions': 11, 'baseline_clicks': 2, 'excess_clicks': 3, 'click_ratio': 2.5, 'percent_increase': 150, 'zero_click_baseline': False, 'threshold_ratio': 1.5} |

</details>
