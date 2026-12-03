# TODO

As of Dec 3, 2026 the pipeline runs end to end:

```
tasks/*.yaml ──▶ agent/ ──▶ step log + screenshots ──▶ report_builder ──▶ findings/
   [x] 12 tasks    [x] loop      [x] detector format          [x] works
```

`python -m pytest tests/` (93 tests) drives a real headless browser with a
scripted model: on a fixture site it walks into one of each defect and checks
every detector flags it, and it runs every task on every real site in `sites/`
through the whole pipeline. What has **not** happened yet is a run with the
real model, which needs an `ANTHROPIC_API_KEY`.

## Next

- [ ] **First live run.** Start small:
  `python runner/run_analysis.py --category ecommerce --site-model claude-code --task remove-item-from-bag`,
  read the report and screenshots, then run everything.
- [ ] **Unclear interaction will rarely fire with a real model.** The detector flags a
  click → back within 5 s of wall-clock time, but one model call takes about that
  long by itself. Logs record real timestamps plus `model_seconds` per step; the
  detector could subtract model time, or count steps instead of seconds.
- [ ] **Moving content hides dead ends.** "Did the click do anything" is a pixel diff
  of before/after screenshots (CSS animations frozen, caret hidden, so a static page
  diffs at 0). A JS carousel or live clock changes the screen on its own, so every
  action on that site reads as a change. Measured on Dec 3 (screen left idle 7 s):
  productivity/antigravity changes ~11,400 px and small-business/claude-code ~110 px;
  every other site is perfectly still. On those two, dead ends won't be detected.
  Fix idea: mask out pixels that change while idle.
- [ ] **Agree on the two exceptions to "screenshots only".** Native browser dialogs
  (alert/confirm) never show up in screenshots, so the harness presses OK and tells
  the model what the dialog said; downloads and new tabs are reported the same way,
  standing in for the browser chrome a person would see. No DOM, URL or selectors
  reach the model. Confirm with the team that this is acceptable.
- [ ] **Task completion is self-reported.** `task_completed` is true when the model
  says `done`. A harness-side check per task would make it trustworthy.

## Gaps in what already exists

- [ ] **Missing site:** `sites/small-business/antigravity/` is empty, but the CSV has 3
  human runs for it. The runner skips it and lists it as skipped in the summary.
- [ ] **Scroll-only tasks:** 6 tasks (small-business and dashboard) have 0 human clicks and
  are mostly scrolling. `inefficient_path` only counts clicks; the CSV's scroll
  baselines (in screen-lengths, parsed by `report_builder/baselines.py`) aren't used
  yet. The agent's scroll step is 600 px, 0.75 of the 800 px viewport.
- [ ] **Error-message judgment:** `agent/detectors.py` is empty. Per CLAUDE.md, the model call
  that judges whether an error message is actually helpful belongs here; today
  `unhelpful_error` only checks whether the same error repeats.
- [ ] **Category definitions:** `docs/categories.md` is empty.
- [ ] **`run_test.py`** at the repo root is still empty; `runner/run_analysis.py` and
  `python -m agent` cover running things.
- [ ] **Threshold tuning:** severity thresholds in `report_builder/analyze.py` are first
  guesses; revisit after real runs.
