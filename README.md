# Taste Labs UX Probe

A computer-use agent that tries to complete tasks on websites and catalogs the
UX defects it runs into. WashU GDG × Taste Labs, Fall 2026.

The agent sees **only screenshots**: no DOM, HTML, accessibility tree, URL or
selectors. That keeps it finding controls the way a person would, which is the
signal we're measuring. When it struggles, that struggle is the finding.

## The pipeline

```
tasks/<category>/*.yaml ──▶ agent/ ──▶ reports/<category>/<model>/
     (what to do)          (does it)     (step log + screenshots)
                                                 │
                                                 ▼
                                         defect_detector/  (flags problems in the log)
                                                 │
                                                 ▼
defect_detector/baselines.csv ──────────▶ report_builder/ ──▶ findings/<category>/<model>/
 (human-walked runs, the reference)       (readable report)    + findings/summary.md
```

1. **Pick a site and a task.** Sites live in `sites/<category>/<model>/`; tasks in `tasks/<category>/`.
2. **Run the agent** on the site. It writes a step log (JSON) and one screenshot per step into `reports/<category>/<model>/`.
3. **Walk the same task as a human** and record it as a column in `defect_detector/baselines.csv`.
4. **Build the report.** `report_builder` runs every detector on the log, compares it against the matching human run (by the log's `category`, `model` and `task`), and writes a markdown report into `findings/`.

`runner/run_analysis.py` does steps 2 and 4 for every site and task in one go.

> **Status (Dec 3, 2026):** the whole pipeline runs and is covered by tests, but only
> with a scripted stand-in for the model. It has not yet been run with Claude itself.
> See [`TODO.md`](TODO.md) for that and the known limitations.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
# put GEMINI_API_KEY_1, _2, ... in .env (see .env.example); run_test.py reads it and
# moves to the next key when one runs out of quota
```

## Running it

```bash
# one task on one site: agent -> step log -> findings report
python run_test.py tasks/ecommerce/claude-code-purchase-an-item.yaml

# same, plus the two post-task checks
python run_test.py tasks/ecommerce/claude-code-purchase-an-item.yaml --expect --probe

# rerun the detectors on a saved log (no API key needed)
python -m report_builder reports/<category>/<model>/<run>.json -o report.md

# tests (no API key needed)
python -m pytest tests/
```

| Option (`run_test.py`) | What it does |
|---|---|
| `--provider` | `gemini` (default) or `anthropic` |
| `--model` | Model that drives the agent. Default `gemini-3.6-flash` for Gemini |
| `--expect` | After a completed task, compare the run with the task's step-by-step `success_criteria` (see `findings/expectation_check.md`) |
| `--probe` | After a completed task, click up to 5 off-task elements that look clickable (see `findings/affordance_probe.md`) |
| `--max-steps N` | Override the task's step limit |
| `--headed` | Show the browser window |
| `--no-report` | Skip report_builder after the run |

`runner/run_analysis.py` and `python -m agent` are from an earlier version of the agent and no longer run.

## How the agent works

Each step:

1. The harness takes a 1280x800 screenshot of the page.
2. Claude gets the task, a one-line-per-step history of its own earlier actions, and that
   screenshot, and calls an `act` tool with one action: `click x,y`, `type text`,
   `key Enter`, `scroll up/down`, `back`, `done` or `give_up`. In the same call it reports
   what it sees: any error message on screen, and whether the thing it needs is visible.
3. The harness performs the action with the mouse and keyboard, waits for the screen to
   settle, and records what happened.

The run stops on `done`, on `give_up`, at the task's step limit, or if the model can't
produce a usable action. Each step is a fresh API call with one screenshot, so cost per
step stays flat.

**What the harness measures but never shows the model:** the page URL, how far the
page (or an inner panel) scrolled, and whether the screen visibly changed. That last
one is a pixel diff of the before/after screenshots, taken with CSS animations frozen
and the text cursor hidden, so an untouched static page diffs at exactly 0.

**Browser chrome.** Native pop-ups (`alert`/`confirm`), downloads and new tabs never
appear in a page screenshot. The harness presses OK on pop-ups and tells the model in
one line of text what appeared, standing in for what a person would see in the browser.

**Starting state.** Some tasks need something set up first (an item already in the bag,
an existing to-do). A task file's `setup` section does that per site before the first
screenshot, by setting browser storage or running a line of script. The model doesn't
see it happen. See [`tasks/example.yaml`](tasks/example.yaml).

**Output per run**, in `reports/<category>/<model>/`:

```
<task>_<YYYYmmdd-HHMMSS>.json                 step log, in the detectors' format
<task>_<YYYYmmdd-HHMMSS>_screenshots/step_01.png   screen the model saw when choosing step 1
                                     ...
                                     final.png     screen after the last action
```

Each entry in the log's `measurements` has the action, click coordinates, the model's
own name for what it clicked and its reasoning, page/screen signatures before and
after, cumulative scroll distance, a timestamp, and the error message / target
visibility the model reported on the *next* screenshot. The full field list is in
[`agent/loop.py`](agent/loop.py) and [`report_builder/README.md`](report_builder/README.md).

## Building one report by hand

```bash
python -m report_builder reports/ecommerce/claude-code/purchase-an-item_20261203-154613.json \
    -o findings/ecommerce/claude-code/purchase-an-item.md \
    -s reports/ecommerce/claude-code/purchase-an-item_20261203-154613_screenshots
```

`-s` points at the screenshots (named `step_01.png`, `step_02.png`, …). The human
baseline is looked up in `defect_detector/baselines.csv` automatically; `-b N`
overrides the click count by hand. See [`report_builder/README.md`](report_builder/README.md)
for every option, the log format, and the Python API.

To try it without running the agent:

```bash
python -m report_builder defect_detector/sample_log.json -o findings/sample_report.md
```

## Folders

| Folder | What's in it |
|---|---|
| `agent/` | The agent (Joshua). `loop.py` runs the screenshot → model → action cycle and writes the step log; `browser.py` drives Chromium (Playwright) and measures page, scroll and screen changes; `models.py` holds the Gemini and Claude calls; `expectation.py` and `probe.py` are the two post-task checks. `run_test.py` runs one task. |
| `tasks/` | Task definitions in YAML, one folder per site category: 12 tasks, 3 per category, named exactly as in `baselines.csv`. `example.yaml` is the template, including per-site starting state. |
| `sites/` | The websites under test, generated by different coding models: `sites/<category>/<model>/` where model is `antigravity`, `claude-code`, or `codex-astra`. The start page is `index.html` or `dist/index.html`; the harness serves each folder on a local port. `small-business/antigravity/` is empty, so its runs are skipped. |
| `runner/` | `run_analysis.py`: the old batch runner. It imports the earlier agent and no longer runs; use `run_test.py`. |
| `reports/` | Raw agent output: step logs and screenshots, `reports/<category>/<model>/`. |
| `defect_detector/` | One deterministic detector per defect category (Jay). Each can run on its own: `python defect_detector/dead_end.py <log.json>`. `baselines.csv` holds the human-walked runs of every task on every site (Jeremy); check what's parsed with `python -m report_builder.baselines`. `sample_log.json` is a hand-written example log. |
| `report_builder/` | Runs all detectors on a log and writes the readable report. Command line or Python import. [Docs](report_builder/README.md). |
| `findings/` | Generated reports (`<category>/<model>/<task>.md`), `summary.md`, and written observations. |
| `tests/` | Pytest suite. `fixtures/site/` is a small page with controls at known positions, so a scripted model can walk into each defect on purpose. `test_pipeline.py` also runs every task on every real site. |
| `baselines/` | Empty for now; the baselines CSV moved to `defect_detector/`. |
| `docs/` | Planning doc, prompts, defect category definitions. |

## Defect categories

| Category | What it means | How it's detected |
|---|---|---|
| `dead_end` | Clicking something does nothing visible | Repeated clicks in the same spot with no visible screen change and no error |
| `discoverability_failure` | The thing you need is hard to find | More than 1500 px of scrolling before the agent reports the target in view |
| `unclear_interaction` | A control doesn't do what it looks like | Clicking to a new page and going straight back within 5 s |
| `unhelpful_error` | An error doesn't say how to fix it | Retrying the same click and getting the same error |
| `inefficient_path` | The task takes far more steps than it should | Agent clicks ≥ 1.5× the human baseline (completed runs only) |

Detection is deterministic where possible. Model calls are reserved for
judgment calls, like whether an error message is actually helpful.
