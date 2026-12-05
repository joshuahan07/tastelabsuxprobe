# codex-astra-make-new-homework-task (codex-astra, agent gemini-3.6-flash)

**Task:** Make New Homework Task · **Site:** WebApp-Codex · **Category:** productivity · **Model:** codex-astra · **Log:** `/Users/joshua_jh/Downloads/tastelabsuxprobe/reports/productivity/codex-astra/20261205T010811Z_codex-astra-make-new-homework-task.json`

## Summary

Over 15 steps the agent used 9 clicks against 2 for a human (4.5×) and ran into **1 UX problem** (1 high).

- **Most serious:** Inefficient path (high) on Whole run. The agent needed 9 clicks to finish the task; a human did it in 2.
- **Types:** Inefficient path

## Human baseline

From `defect_detector/baselines.csv` (WebApp-Codex, "Make New Homework Task").

| | Human | Agent |
|---|---|---|
| Clicks | 2 | 9 |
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

The agent needed 9 clicks to finish the task; a human did it in 2. That's 4.5x as many (7 extra).

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | 20261205T010811Z_codex-astra-make-new-homework-task-inefficient_path-001 |
| `category` | inefficient_path |
| `severity` | None |
| `site` | WebApp-Codex |
| `task` | Make New Homework Task |
| `step` | None |
| `steps` | [1, 2, 4, 5, 6, 7, 8, 9, 10] |
| `page` | None |
| `expected` | Task completed in about 2 clicks, as in the human benchmark |
| `observed` | Agent used 9 clicks (4.5x the human benchmark) |
| `evidence` | ['20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_01.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_02.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_04.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_05.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_06.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_07.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_08.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_09.png', '20261205T010811Z_codex-astra-make-new-homework-task_screenshots/step_10.png'] |
| `metrics` | {'clicks': 9, 'total_actions': 15, 'baseline_clicks': 2, 'excess_clicks': 7, 'click_ratio': 4.5, 'percent_increase': 350, 'zero_click_baseline': False, 'threshold_ratio': 1.5} |

</details>
