# TODO

What's left before the pipeline runs end to end. As of Dec 1, 2026, the back
half works (`defect_detector/`, `report_builder/`, `baselines/baselines.csv`);
the front half that runs the agent and produces a step log does not exist yet.
Every file listed as "empty" below is 0 bytes in the repo.

```
tasks/*.yaml ──▶ agent/ ──▶ step log + screenshots ──▶ report_builder ──▶ findings/
   [ ] empty       [ ] empty     [ ] not produced yet        [x] works
```

## Blocking: needed for a single end-to-end run

### 1. Task definitions (`tasks/`)
- [ ] Fill in `tasks/example.yaml` as the template (currently empty).
- [ ] Write the 12 task files, 3 per category, matching `baselines/baselines.csv`:

  | Category | Tasks |
  |---|---|
  | `productivity` | Make New Homework Task · Change Name of Task · Delete a Task |
  | `ecommerce` | Purchase an Item · Remove Item from Bag · Change Size of an Item Already in Bag |
  | `small-business` | View a Specific Category of Options to Purchase · View the Address of Shop · View Reviews of Shop |
  | `dashboard` | Export report · Change Viewing Timeframe · View Specific Sale |

- [ ] Each task needs: the instruction given to the model, any starting state
  (e.g. "Remove Item from Bag" needs something in the bag first), and how to tell
  it's done.
- [ ] Task and category names must match the CSV wording, or the baseline lookup fails.

### 2. Browser control (`agent/browser.py`, empty)
- [ ] Open a site, take a screenshot, click at (x, y), type, scroll, go back, read the current URL.
- [ ] Serve each `sites/<category>/<model>/` folder locally. The entry point varies:
  `index.html` for most, `dist/index.html` for `codex-astra`.
- [ ] Fixed viewport size so screenshots and scroll distances are comparable across runs.

### 3. Agent loop (`agent/loop.py`, empty; Joshua)
- [ ] Each step: screenshot → model (with the task) → action → perform it → repeat.
- [ ] Actions: `click x,y`, `type text`, `scroll`, `back`, `done`, `give_up`.
- [ ] Stop on done, give up, or a max-step limit.
- [ ] **Only screenshots go to the model.** No DOM, HTML, accessibility tree or selectors (see CLAUDE.md).

### 4. Step log output
The detectors read the fields below (format: `report_builder/README.md`, example:
`defect_detector/sample_log.json`). Under the screenshot-only rule:

| Field | Source |
|---|---|
| `step`, `timestamp`, `action`, `coordinates`, `input_value` | The loop itself |
| `page_before` / `page_after` | Browser URL (recorded, never shown to the model) |
| `scroll_distance` | Browser scroll position before/after |
| `state_changed` | Pixel diff of the before/after screenshots |
| `target` | The model's own description of what it clicked ("Place Order button"), not an element ID |
| `error_message` | The model reporting an error it sees, or OCR on the screenshot |
| `target_found` | The model saying whether the thing it's looking for is visible |

- [ ] Agree on how each field is filled with whoever owns the detectors before building.
- [ ] Top-level keys `category`, `model`, `task` on every log (needed for the baseline match).
- [ ] Save `reports/<category>/<model>/<run>.json` plus `<run>_screenshots/step_01.png`, `step_02.png`, …

### 5. Run-everything command (`runner/run_analysis.py`, `run_test.py`, both empty)
- [ ] Loop over every site × task: run the agent, then `report_builder`, writing
  `findings/<category>/<model>/<task>.md`.
- [ ] A cross-run summary (e.g. findings per site/model) would be the natural next step.

### 6. Setup files
- [ ] `requirements.txt` (empty): browser library (likely Playwright), model API client, PyYAML.
- [ ] `.env.example` (empty): API key variable(s).
- [ ] Setup steps in the root README.

## Gaps in what already exists

- [ ] **Missing site:** `sites/small-business/antigravity/` is empty, but the CSV has 3 human runs for it.
- [ ] **Page changes on single-page sites:** the sample log moves between URLs (`/products`, `/checkout`).
  Most generated sites are single pages, so the URL may never change. `unclear_interaction` and
  `discoverability` group by page, so they may need to use screen changes instead.
- [ ] **Scroll-only tasks:** 6 tasks (small-business and dashboard) have 0 human clicks and are mostly
  scrolling. `inefficient_path` only counts clicks; the CSV's scroll baselines (in screen-lengths)
  aren't used yet. Needs a scroll comparison, with a px ↔ screen-length conversion from the viewport height.
- [ ] **Error-message judgment:** `agent/detectors.py` is empty. Per CLAUDE.md, the model call that
  judges whether an error message is actually helpful belongs here; today `unhelpful_error` only
  checks whether the same error repeats.
- [ ] **Category definitions:** `docs/categories.md` is empty.
- [ ] **Tests:** none for the detectors, baseline parsing or report builder.
- [ ] **Threshold tuning:** severity thresholds in `report_builder/analyze.py` are first guesses;
  revisit after real runs.

## Suggested order

1. Task files + setup files (quick, unblocks everything).
2. Browser control.
3. Agent loop, then step log output (settle the field sources in section 4 first).
4. Run-everything command.
5. One real run on one site; then tune thresholds and resolve the single-page question.
