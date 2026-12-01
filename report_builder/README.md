# report_builder

Turns raw defect-detector output into a report a person would actually read.

The detectors in `defect_detector/` print things like:

```
[FLAG] Potentially unhelpful error message
Steps: 17-18
Page: /checkout
Error message: "Invalid input."
Attempts with same error: 2
```

`report_builder` runs those detectors on an agent step log and writes this instead:

```markdown
## Unhelpful error · Medium

**Checkout page (`/checkout`), steps 17–18**

![Step 17](screenshots/step_17.png)

The agent clicked the Place Order button twice. Each time the page said "Invalid input."
without saying what was wrong, so it kept retrying the same thing. It only moved on at
step 19 after changing the Zip Code field, which the error never pointed to.
```

See [`findings/sample_report.md`](../findings/sample_report.md) for a full example generated from
`defect_detector/sample_log.json`.

Everything here is deterministic: severity comes from fixed thresholds and the
explanations are filled in from the log. No model calls.

## Command line

Run from the repo root:

```bash
# print the report to the terminal
python -m report_builder defect_detector/sample_log.json

# write it to a file, with screenshots embedded
python -m report_builder reports/ecommerce/claude-code/run_01.json \
    -o findings/ecommerce/claude-code/run_01.md \
    -s reports/ecommerce/claude-code/run_01_screenshots \
    -b 5 -t "Ecommerce checkout (claude-code)"
```

`python report_builder/cli.py ...` works too.

| Option | What it does |
|---|---|
| `LOG` | Path to the step log JSON (required) |
| `-o, --output FILE` | Write the report here. Default: print to stdout |
| `-s, --screenshots DIR` | Folder of per-step screenshots to embed |
| `--screenshot-pattern` | Screenshot filename pattern. Default: `step_{step:02d}.png` |
| `-b, --baseline-clicks N` | How many clicks a human needed for the same task |
| `-t, --title TEXT` | Report title |
| `-f, --format` | `markdown` (default) or `json` |
| `--no-evidence` | Leave out the raw detector output under each finding |

Exits with code 1 and a message on stderr if the log is missing or malformed.

## Python

```python
from report_builder import build_report, analyze, render_markdown, render_summary

# one call: analyze + render (+ write, if output_path is given)
markdown = build_report(
    "run.json",
    "findings/run.md",
    screenshots_dir="shots/",
    baseline_clicks=5,
)

# or step by step
report = analyze("run.json", baseline_clicks=5)   # also accepts a parsed log dict
for finding in report.findings:                    # sorted most severe first
    print(finding.category, finding.severity, finding.steps)
markdown = render_markdown(report, output_path="findings/run.md")
overview = render_summary(report)                  # just the summary section
```

`analyze` raises `report_builder.LogError` if the log can't be read.

## Input: the step log

A JSON object with a `steps` list. Each step:

| Field | Example | Used by |
|---|---|---|
| `step` | `17` | all |
| `timestamp` | `84.2` (seconds from start) | unclear_interaction |
| `action` | `"click"`, `"scroll"`, `"input"`, `"back"` | all |
| `coordinates` | `[980, 840]` | dead_end, unhelpful_error |
| `target` | `"place_order_button"` | dead_end, unhelpful_error, unclear_interaction |
| `input_value` | `"63130"` | (shown in evidence) |
| `page_before` / `page_after` | `"/checkout"` | most detectors |
| `state_changed` | `false` | dead_end |
| `scroll_distance` | `600` | discoverability |
| `error_message` | `"Invalid input."` or `null` | unhelpful_error |
| `target_found` | `true` | discoverability |

Optional top-level keys `task`, `site`, `category`, `model` are shown at the top
of the report, and `human_baseline_clicks` sets the baseline if `-b` isn't given.

If the steps lack a field a detector needs, that detector is skipped with a
warning and the rest of the report still builds.

## Output: the Finding schema

Every detector's flags are normalized into one shape (`schema.py`). This is also
what `--format json` writes, so a web version of the report can read it directly.

| Field | Meaning |
|---|---|
| `category` | `dead_end`, `discoverability_failure`, `unclear_interaction`, `unhelpful_error`, `inefficient_path` |
| `severity` | `high`, `medium`, `low` |
| `page` | URL path where it happened; `null` for whole-run findings |
| `steps` | Every log step involved |
| `summary` | Plain-English explanation |
| `screenshot_step` | Which step's screenshot best shows the problem |
| `evidence` | The detector's raw output, unchanged |

## Severity thresholds

Set at the top of `analyze.py`. These are first guesses; tune them as real runs come in.

| Category | High | Medium | Low |
|---|---|---|---|
| Dead end | ≥ 3 repeated no-op clicks | 2 | — |
| Unhelpful error | ≥ 3 retries with the same error | 2 | — |
| Discoverability failure | ≥ 3000 px scrolled | ≥ 1500 px | — |
| Unclear interaction | went back within 2 s | within 4 s | within 5 s |
| Inefficient path | ≥ 2.5× human clicks | ≥ 1.5× | — |

## Files

| File | Purpose |
|---|---|
| `schema.py` | `Finding` and `Report` dataclasses, category and severity names |
| `analyze.py` | Loads the log, runs each detector, converts flags to Findings |
| `render.py` | Markdown and JSON output |
| `cli.py`, `__main__.py` | Command line |
| `__init__.py` | Public API, `build_report` |
