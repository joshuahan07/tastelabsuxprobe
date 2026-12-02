# UX findings: sample run

**Task:** Purchase an Item · **Category:** ecommerce · **Model:** claude-code · **Log:** `defect_detector/sample_log.json`

## Summary

Over 20 steps the agent used 13 clicks against 16 for a human (0.8×) and ran into **4 UX problems** (1 high, 3 medium).

- **Most serious:** Dead end (high) on Products page, steps 2–4. The agent clicked the Filter Wireless checkbox 3 times in a row and nothing on the screen changed.
- **Where:** Products page (3 findings), Checkout page (1 finding)
- **Types:** Dead end, Discoverability failure, Unclear interaction, Unhelpful error

## Human baseline

From `baselines/baselines.csv` (Ecommerce-Claude, "Purchase an Item").

| | Human | Agent |
|---|---|---|
| Clicks | 16 | 13 |
| Scrolled | Down ~1 screen-length | |
| Pages visited | 3 | |
| Went backward | No | |
| Completed | Yes | |

## All findings

| # | Category | Severity | Where |
|---|---|---|---|
| 1 | Dead end | High | Products page, steps 2–4 |
| 2 | Discoverability failure | Medium | Products page, steps 5–8 |
| 3 | Unclear interaction | Medium | Products page, steps 8–9 |
| 4 | Unhelpful error | Medium | Checkout page, steps 17–18 |

---

## Dead end · High

**Products page (`/products`), steps 2–4**

_Screenshot: `step_04.png` (no screenshot folder given)_

The agent clicked the Filter Wireless checkbox 3 times in a row and nothing on the screen changed. With no visible response, it couldn't tell whether the click registered or what to do instead.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `steps` | [2, 3, 4] |
| `page` | /products |
| `target` | filter_wireless_checkbox |
| `coordinates` | [200, 600] |
| `failed_attempts` | 3 |

</details>

---

## Discoverability failure · Medium

**Products page (`/products`), steps 5–8**

_Screenshot: `step_08.png` (no screenshot folder given)_

The agent scrolled 3 times (2,100 px) before it found “Product Title Wh1000” at step 8. What it needed was buried well below the fold.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `steps` | [5, 6, 7, 8] |
| `page` | /products |
| `total_scroll_distance` | 2100 |
| `scroll_actions` | 3 |
| `target_found` | product_title_wh1000 |
| `found_at_step` | 8 |

</details>

---

## Unclear interaction · Medium

**Products page (`/products`), steps 8–9**

_Screenshot: `step_08.png` (no screenshot folder given)_

The agent clicked “Product Title Wh1000”, landed on `/products/wh-1000/reviews`, and went back 2.3 s later. The control didn't lead where it looked like it would.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `click_step` | 8 |
| `back_step` | 9 |
| `original_page` | /products |
| `destination_page` | /products/wh-1000/reviews |
| `target` | product_title_wh1000 |
| `elapsed_seconds` | 2.30 |

</details>

---

## Unhelpful error · Medium

**Checkout page (`/checkout`), steps 17–18**

_Screenshot: `step_17.png` (no screenshot folder given)_

The agent clicked the Place Order button twice. Each time the page said "Invalid input." without saying what was wrong, so it kept retrying the same thing. It only moved on at step 19 after changing the Zip Code field, which the error never pointed to.

<details><summary>Raw detector output</summary>

| Field | Value |
|---|---|
| `steps` | [17, 18] |
| `action` | click |
| `target` | place_order_button |
| `page` | /checkout |
| `error_message` | Invalid input. |
| `attempts` | 2 |

</details>
