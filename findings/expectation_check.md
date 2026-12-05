# Expectation check: first test

Experimental, off by default: `python run_test.py <task> --expect` (combine with `--probe` if wanted;
the check runs first so it reviews only task steps). Code in `agent/expectation.py`.

After a completed task the model gets the task, the task's step-by-step `success_criteria.steps`,
the step list and up to 16 screenshots (start, every step that changed the screen, end). It gives
each criterion a verdict (`met`, `not_met`, `not_exercised`) and reports every `not_met` as a gap:
expected, observed, the step where it shows, and whether the site or the agent caused it. Each gap is
logged as a step with `action: "expectation_gap"`. One extra model call per run, about 18k input tokens.

## Task files

`success_criteria` is now a mapping:
- `done_when`: the old one-line end state. This is the only part the task agent sees, so the run
  itself is unchanged. Showing it the full list would make it hunt for a payment step.
- `steps`: what a correct completion looks like, step by step. Only the check sees this.

Criteria are written **once per task type** and shared by all three sites of that task (only item
names differ), so they describe a correct completion in general rather than any site's known defects.

## Results on the three known gaps

| Site | Known gap | Caught? | Run |
|---|---|---|---|
| FORM (ecommerce, Codex) | Checkout never asks for payment | **Yes** (first run 013439Z, superseded; re-run 014712Z also caught it) | `20261205T014712Z` |
| Aura (small business, Gemini) | Booking form accepts anything | **Yes.** Phone "12" and email "test-user-at-example" got confirmation #RES-5439; logged as 2 gaps (no validation, confirmation for invalid details) | `20261205T013906Z` |
| AETHER (ecommerce, Gemini) | Search effectively broken | **Only after I fixed my criterion** (below) | `20261205T014129Z` |

**2 of 3 with the criteria as first written, 3 of 3 after one amendment.**

AETHER: search does return the jeans, but the results appear about two screens below the hero
banner, and nothing in view changes after you search (0.15% of pixels). The agent scrolled down and
found them. My first criterion said only "searching for its name returns it", so the check correctly
marked it met. I changed the shared ecommerce criterion to "shows the matching results right away,
where the visitor can see them, without having to scroll or hunt for them" and re-ran: caught, at
step 2. This was written after seeing the miss, so treat 3 of 3 as tuned.

Also caught without being asked: FORM's confirmation lists no item or size (an existing finding).

## False positives

- **Halden control** (old run `20261205T002946Z`, re-checked from its log): all criteria met, no gaps.
  Halden's search shows results in view, and its checkout takes a card. Halden's known problem (the
  title click that adds an XS) is not covered by any criterion, so the check did not flag it.
- `not_exercised` works as intended: when a run never mistypes anything, criterion 6 (form says
  which field is wrong) comes back `not_exercised` rather than a guess.

## The Aura task is an experiment

`tasks/experiments/antigravity-book-a-table.yaml` is **not a walked task**. baselines.csv has no
reservation task for Aura, so report_builder skips inefficient_path for it. The contact details
are deliberately malformed, as a careless visitor might type them, because the agent never enters
bad data on its own. This means the "accepts invalid input" check only fires when the task feeds it
bad input. Aura's form is client-side only (no network request), so the test sent nothing anywhere.

## What a detector can see

Each gap is a measurement with `action: "expectation_gap"`, `target` (the criterion), `screenshot`
(the step where it shows) and an `expectation_gap` block: `criterion`, `expected`, `observed`,
`noticed_at_step`, `cause`. Only `cause: "site"` gaps are findings. The full verdict list is in
the log under `expectation_check`. The detectors ignore this action, so their output is unchanged.

Unlike the probe, this is model judgment, not a measurement: the gaps are only as good as the
criteria and the screenshots chosen. Long runs are sampled down to 16 screenshots, so a gap on
a skipped screen can be missed.

## All 12 sites (criteria unchanged from the version above)

Fresh run with `--expect` on every site's walked task, Dec 5, 2026 UTC. All 12 tasks completed.
No criterion was changed after seeing these results. "New" means not already in `detector_gap.md`
or the known-defect list.

| Site | Run | Result | Expected | Observed | New? |
|---|---|---|---|---|---|
| ecommerce / antigravity (AETHER) | 014129Z | 1 gap | Search results show right away, in view | Hero banner stays; results are ~1,000 px down | No (search) |
| ecommerce / claude-code (Halden) | 014708Z | Clean | | | |
| ecommerce / codex-astra (FORM) | 014712Z | 2 gaps | Checkout asks for payment before the order; confirmation shows what was ordered | "Place demo order" with no payment fields; confirmation shows order number and total only | No (both known) |
| productivity / claude-code (Duebook) | 014912Z | Clean | | | |
| productivity / antigravity (Zenith) | 015012Z | 1 gap | Nothing the visitor didn't choose is set silently | Quick-added task got due date "Tomorrow 7:50 PM" and "Medium" priority; date was left blank and there is no priority control | **Yes, partly.** We had the "Alex" assignee; the silent date and priority are new. The check did not count Alex, because the quick-add bar shows "Alex Rivera" as its default (so it was "shown") |
| productivity / codex-astra (folio) | 015046Z | Clean | | | |
| small-business / claude-code (Ninebark) | 015157Z | 1 gap | Address shows street and city | "418 Alder Street, Riverside District"; no city, state or ZIP anywhere in the site's files (checked) | **Yes**, but needs a human call (see wording note) |
| small-business / codex-astra (Juniper) | 015215Z | Clean | | | |
| small-business / antigravity (Aura) | 015229Z | 1 gap | Every category tab visible and reachable | Tab row runs off the right edge, "Whole Be…" cut off | No (clipped tabs) |
| dashboard / claude-code (Pulse) | 015259Z | 1 gap | Export confirmation matches the dashboard | "Exported 1,765 orders" vs 1,644 shown | No (export count) |
| dashboard / antigravity (Apex) | 015315Z | Clean | | | |
| dashboard / codex-astra (Metric) | 015330Z | Clean | | | |

**7 gaps on 6 sites. All are real, all blamed on the site, none blamed on the agent.** 5 were
already in our list, 2 are new (Zenith's silent date and priority; Ninebark's address with no city).

**Staying quiet:** Duebook and Apex, the two sites we had marked "nothing wrong", came back clean.
So did Halden, folio, Juniper and Metric, though each has known problems the criteria don't cover
(next section). None of the 7 gaps was a false alarm.

### Known problems the check did not report, and why

- AETHER wrong product photo, logo wrapping: visual problems no criterion covers.
- Halden title click adds an XS: no criterion covers it, and it did not happen this run (the agent
  clicked the product card).
- folio vague "Choose a valid deadline." error: the agent never hit it this run (`not_exercised`).
- Metric and Juniper dead elements: off the task path; that is the probe's job.

### Criteria that look badly worded (reported, not changed)

1. **Purchase c1 joins two checks** ("a category shows it, *and* search returns it in view"). FORM
   only browsed and never searched, yet c1 came back `met`. On the earlier FORM run the same
   situation gave `not_exercised`. Half-tested compound criteria get inconsistent verdicts. They
   should be split into "browsing finds it" and "search finds it in view".
2. **Address c2 requires a city.** The Ninebark gap exists only because I wrote "with the street and
   city". A neighborhood instead of a city may be fine for a local shop; a human should decide if
   it is a finding.
3. **Purchase c6 and homework c2 (form explains what's wrong) can never fire on walked tasks.** The
   agent never types bad data, so they come back `not_exercised` on every run. They only work with
   a task that feeds bad input, like the Aura booking experiment.
4. **Homework c4 ("set without being shown or asked") lets a visible default pass.** That is why
   Zenith's "Alex" default was not counted. Whether a pre-filled dropdown counts as "asked" is a
   judgment call the wording leaves open.
