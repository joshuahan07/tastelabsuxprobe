# codex-astra-view-specific-sale (codex-astra, agent gemini-3.6-flash)

**Task:** View Specific Sale · **Site:** Dashboard-Codex · **Category:** dashboard · **Model:** codex-astra · **Log:** `reports/dashboard/codex-astra/20261205T002249Z_codex-astra-view-specific-sale.json`

## Summary

Over 4 steps the agent used 3 clicks where a human needed none and ran into **1 UX problem** (1 medium).

- **Most serious:** Inefficient path (medium) on Whole run. The agent needed 3 clicks to finish the task; a human did it without clicking at all (by scrolling).
- **Types:** Inefficient path

## Human baseline

From `defect_detector/baselines.csv` (Dashboard-Codex, "View Specific Sale").

| | Human | Agent |
|---|---|---|
| Clicks | 0 | 3 |
| Scrolled | Down ~1 screen-length | |
| Pages visited | 1 | |
| Went backward | No | |
| Completed | Yes | |

> May need to click on search bar to find specific order
> Dashboard sites were mostly very simple, almost static websites, so not much clicking to do

## All findings

| # | Category | Severity | Where |
|---|---|---|---|
| 1 | Inefficient path | Medium | Whole run |

---

## Inefficient path · Medium

**Whole run**

The agent needed 3 clicks to finish the task; a human did it without clicking at all (by scrolling).

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | 20261205T002249Z_codex-astra-view-specific-sale-inefficient_path-001 |
| `category` | inefficient_path |
| `severity` | None |
| `site` | Dashboard-Codex |
| `task` | View Specific Sale |
| `step` | None |
| `steps` | [1, 2, 4] |
| `page` | None |
| `expected` | Task can be completed with 0 clicks, as in the human benchmark |
| `observed` | Agent used 3 clicks where the human benchmark used none; a clickable alternative may still be a reasonable path |
| `evidence` | ['20261205T002249Z_codex-astra-view-specific-sale_screenshots/step_01.png', '20261205T002249Z_codex-astra-view-specific-sale_screenshots/step_02.png', '20261205T002249Z_codex-astra-view-specific-sale_screenshots/step_04.png'] |
| `metrics` | {'clicks': 3, 'total_actions': 4, 'baseline_clicks': 0, 'excess_clicks': 3, 'click_ratio': None, 'percent_increase': None, 'zero_click_baseline': True, 'threshold_ratio': 1.5} |

</details>
