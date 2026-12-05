# claude-code-add-assignment (claude-code, agent gemini-3.6-flash)

**Task:** Make New Homework Task · **Site:** https://joshuahan07.github.io/tastelabsuxprobe/sites/productivity/claude-code/ · **Category:** productivity · **Model:** claude-code · **Log:** `/Users/joshua_jh/Downloads/tastelabsuxprobe/reports/productivity/claude-code/20261202T042021Z_claude-code-add-assignment.json`

## Summary

Over 11 steps the agent used 8 clicks against 5 for a human (1.6×) and ran into **1 UX problem** (1 medium).

- **Most serious:** Inefficient path (medium) on Whole run. The agent needed 8 clicks to finish the task; a human did it in 5.
- **Types:** Inefficient path

## Human baseline

From `baselines/baselines.csv` (WebApp-Claude, "Make New Homework Task").

| | Human | Agent |
|---|---|---|
| Clicks | 5 | 8 |
| Scrolled | 0 | |
| Pages visited | 1 | |
| Went backward | No | |
| Completed | Yes | |

> Extra Optional Steps, such as adding notes to task

## All findings

| # | Category | Severity | Where |
|---|---|---|---|
| 1 | Inefficient path | Medium | Whole run |

---

## Inefficient path · Medium

**Whole run**

The agent needed 8 clicks to finish the task; a human did it in 5. That's 1.6x as many (3 extra).

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `baseline_clicks` | 5 |
| `observed_clicks` | 8 |
| `excess_clicks` | 3 |
| `click_ratio` | 1.60 |
| `percent_increase` | 60.00 |

</details>
