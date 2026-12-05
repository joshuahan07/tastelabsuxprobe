# UX findings: Change Size of an Item Already in Bag

**Task:** Change Size of an Item Already in Bag · **Site:** Ecommerce-Gemini · **Log:** `defect_detector/sample_log.json`

## Summary

Over 18 steps the agent used 14 clicks against 3 for a human (4.7×) and ran into **5 UX problems** (4 high, 1 medium).

- **Most serious:** Dead end (high) on Bag page, steps 2–4. The agent clicked the spot at (612, 388) 3 times in a row and nothing on the screen changed.
- **Where:** Shop page (2 findings), Bag page (1 finding), Hoodie page (1 finding)
- **Types:** Dead end, Unclear interaction, Unhelpful error, Inefficient path, Discoverability failure

## Human baseline

From `defect_detector/baselines.csv` (Ecommerce-Gemini, "Change Size of an Item Already in Bag").

| | Human | Agent |
|---|---|---|
| Clicks | 3 | 14 |
| Scrolled | 0 | |
| Pages visited | 1 | |
| Went backward | No | |
| Completed | Yes | |

> Had to add new item, then remove old item

## All findings

| # | Category | Severity | Where |
|---|---|---|---|
| 1 | Dead end | High | Bag page, steps 2–4 |
| 2 | Unclear interaction | High | Shop page, steps 9–10 |
| 3 | Unhelpful error | High | Hoodie page, steps 12–14 |
| 4 | Inefficient path | High | Whole run |
| 5 | Discoverability failure | Medium | Shop page, steps 6–8 |

---

## Dead end · High

**Bag page (`/bag`), steps 2–4**

_Screenshot: `step_04.png` (no screenshot folder given)_

The agent clicked the spot at (612, 388) 3 times in a row and nothing on the screen changed. With no visible response, it couldn't tell whether the click registered or what to do instead.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | synthetic_001-dead_end-001 |
| `category` | dead_end |
| `severity` | None |
| `site` | Ecommerce-Gemini |
| `task` | Change Size of an Item Already in Bag |
| `step` | 2 |
| `steps` | [2, 3, 4] |
| `page` | /bag |
| `expected` | Clicking an element produces a visible response or state change |
| `observed` | 3 consecutive clicks within 15px of (612, 388) left the page signature unchanged and no error was reported |
| `evidence` | ['runs/synthetic_001/step_02.png', 'runs/synthetic_001/step_03.png', 'runs/synthetic_001/step_04.png'] |
| `metrics` | {'failed_attempts': 3, 'coords': [[612, 388], [619, 394], [608, 397]], 'max_distance_px': 9.8} |

</details>

---

## Unclear interaction · High

**Shop page (`/shop`), steps 9–10**

_Screenshot: `step_09.png` (no screenshot folder given)_

The agent clicked the spot at (420, 510), landed on `/shop/hoodie/reviews`, and went back 2 s later. The control didn't lead where it looked like it would.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | synthetic_001-unclear_interaction-001 |
| `category` | unclear_interaction |
| `severity` | None |
| `site` | Ecommerce-Gemini |
| `task` | Change Size of an Item Already in Bag |
| `step` | 9 |
| `steps` | [9, 10] |
| `page` | /shop |
| `expected` | Clicked element leads where its appearance suggests |
| `observed` | Click at (420, 510) navigated from /shop to /shop/hoodie/reviews; agent went back after 2.0s |
| `evidence` | ['runs/synthetic_001/step_09.png', 'runs/synthetic_001/step_10.png'] |
| `metrics` | {'coords': [420, 510], 'original_page': '/shop', 'destination_page': '/shop/hoodie/reviews', 'elapsed_seconds': 2.0, 'threshold_seconds': 5.0, 'reasoning': 'clicking the hoodie title to open its product page'} |

</details>

---

## Unhelpful error · High

**Hoodie page (`/shop/hoodie`), steps 12–14**

_Screenshot: `step_14.png` (no screenshot folder given)_

The agent clicked the spot at (900, 450) 3 times. Each time the page said "Invalid selection." without saying what was wrong, so it kept retrying the same thing.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | synthetic_001-unhelpful_error-001 |
| `category` | unhelpful_error |
| `severity` | None |
| `site` | Ecommerce-Gemini |
| `task` | Change Size of an Item Already in Bag |
| `step` | 12 |
| `steps` | [12, 13, 14] |
| `page` | /shop/hoodie |
| `expected` | Error message explains what is wrong and how to fix it |
| `observed` | Error reads 'Invalid selection.', agent retried the same click 3 times without a corrective action in between |
| `evidence` | ['runs/synthetic_001/step_12.png', 'runs/synthetic_001/step_13.png', 'runs/synthetic_001/step_14.png'] |
| `metrics` | {'attempts': 3, 'coords': [[900, 450], [906, 455], [897, 446]], 'error_message': 'Invalid selection.'} |

</details>

---

## Inefficient path · High

**Whole run**

The agent needed 14 clicks to finish the task; a human did it in 3. That's 4.7x as many (11 extra).

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | synthetic_001-inefficient_path-001 |
| `category` | inefficient_path |
| `severity` | None |
| `site` | Ecommerce-Gemini |
| `task` | Change Size of an Item Already in Bag |
| `step` | None |
| `steps` | [1, 2, 3, 4, 5, 9, 11, 12, 13, 14, 15, 16, 17, 18] |
| `page` | None |
| `expected` | Task completed in about 3 clicks, as in the human benchmark |
| `observed` | Agent used 14 clicks (4.67x the human benchmark) |
| `evidence` | ['runs/synthetic_001/step_01.png', 'runs/synthetic_001/step_02.png', 'runs/synthetic_001/step_03.png', 'runs/synthetic_001/step_04.png', 'runs/synthetic_001/step_05.png', 'runs/synthetic_001/step_09.png', 'runs/synthetic_001/step_11.png', 'runs/synthetic_001/step_12.png', 'runs/synthetic_001/step_13.png', 'runs/synthetic_001/step_14.png', 'runs/synthetic_001/step_15.png', 'runs/synthetic_001/step_16.png', 'runs/synthetic_001/step_17.png', 'runs/synthetic_001/step_18.png'] |
| `metrics` | {'clicks': 14, 'total_actions': 18, 'baseline_clicks': 3, 'excess_clicks': 11, 'click_ratio': 4.67, 'percent_increase': 367, 'zero_click_baseline': False, 'threshold_ratio': 1.5} |

</details>

---

## Discoverability failure · Medium

**Shop page (`/shop`), steps 6–8**

_Screenshot: `step_08.png` (no screenshot folder given)_

The agent scrolled 3 times (2,300 px) before what it needed came into view at step 8. It was buried well below the fold.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `id` | synthetic_001-discoverability-001 |
| `category` | discoverability |
| `severity` | None |
| `site` | Ecommerce-Gemini |
| `task` | Change Size of an Item Already in Bag |
| `step` | 6 |
| `steps` | [6, 7, 8] |
| `page` | /shop |
| `expected` | Intended target is reachable within 1500px of scrolling |
| `observed` | Agent scrolled 2300px over 3 scroll actions before reporting the target found at step 8 |
| `evidence` | ['runs/synthetic_001/step_06.png', 'runs/synthetic_001/step_07.png', 'runs/synthetic_001/step_08.png'] |
| `metrics` | {'scroll_distance_px': 2300, 'scroll_actions': 3, 'found_at_step': 8, 'threshold_px': 1500} |

</details>
