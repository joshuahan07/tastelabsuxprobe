# codex-astra-make-new-homework-task (codex-astra, agent gemini-3.6-flash)

**Task:** Make New Homework Task · **Site:** WebApp-Codex · **Category:** productivity · **Model:** codex-astra · **Log:** `/Users/joshua_jh/Downloads/tastelabsuxprobe/reports/productivity/codex-astra/20261205T003505Z_codex-astra-make-new-homework-task.json`

## Summary

Over 8 steps the agent used 7 clicks against 2 for a human (3.5×) and ran into **1 UX problem** (1 high).

- **Most serious:** Inefficient path (high) on Whole run. The agent needed 7 clicks to finish the task; a human did it in 2.
- **Types:** Inefficient path

## Human baseline

From `defect_detector/baselines.csv` (WebApp-Codex, "Make New Homework Task").

| | Human | Agent |
|---|---|---|
| Clicks | 2 | 7 |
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

The agent needed 7 clicks to finish the task; a human did it in 2. That's 3.5x as many (5 extra).

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | 20261205T003505Z_codex-astra-make-new-homework-task-inefficient_path-001 |
| `category` | inefficient_path |
| `severity` | None |
| `site` | WebApp-Codex |
| `task` | Make New Homework Task |
| `step` | None |
| `steps` | [1, 2, 4, 5, 6, 7, 8] |
| `page` | None |
| `expected` | Task completed in about 2 clicks, as in the human benchmark |
| `observed` | Agent used 7 clicks (3.5x the human benchmark) |
| `evidence` | ['20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_01.png', '20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_02.png', '20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_04.png', '20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_05.png', '20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_06.png', '20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_07.png', '20261205T003505Z_codex-astra-make-new-homework-task_screenshots/step_08.png'] |
| `metrics` | {'clicks': 7, 'total_actions': 8, 'baseline_clicks': 2, 'excess_clicks': 5, 'click_ratio': 3.5, 'percent_increase': 250, 'zero_click_baseline': False, 'threshold_ratio': 1.5} |

</details>
