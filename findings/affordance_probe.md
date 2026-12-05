# Affordance probe: first test

Experimental, off by default: `python run_test.py <task> --probe`. Code in `agent/probe.py`.
After a completed task the model looks at the final screenshot and lists up to 5 elements that look
clickable but were not part of the task. The harness clicks each one and logs it as action `probe`.
Between probes the harness reloads the page; if the reloaded screen differs from the planned one
it asks the model again on the new screen (at most 3 planning calls). Cost: 1 to 3 extra model calls a run.

Runs (Dec 5, 2026 UTC): Zenith `20261205T010700Z`, Metric `20261205T010735Z`, folio `20261205T010811Z`.

## Known defects surfaced

| Site | Known defect | Probed? | Result in log |
|---|---|---|---|
| Zenith | Priority tags dead | No | Probed `#Security` and `#Executive` topic tags instead (both dead) |
| Zenith | Status tags dead | No | |
| Metric | Chevron opens a different window | Yes (workspace switcher chevron) | `responded`. It opened Settings. Only the screenshot shows it went somewhere unexpected |
| Metric | Profile picture decorative | Yes | Dead |
| Metric | Highlighted card not clickable | No | |
| folio | Upside-down chevron dead | No | |
| folio | Profile picture dead | Planned, then dropped on a re-plan | Probed and dead on an earlier run that was discarded for a harness bug (that click was the run's first probe, so the result holds) |

**2 of 7 surfaced on these runs** (Metric chevron and avatar). Only 1 of them, the Metric avatar,
shows up as "dead" in the data; the chevron shows as a working click. With the earlier folio
avatar result, 3 of 7.

## Dead elements the probe found that are not on the known list

Verified by clicking each one outside the agent and recording every effect (DOM changes, URL,
storage, downloads, new windows), compared against a click on blank space. The page code was
used only for this check and never shown to the model.

| Site | Element | Verified | Notes |
|---|---|---|---|
| Metric | Date range chip "Oct 2 – Oct 31, 2026" | Dead | Plain span styled like a button |
| folio | "Medium" priority tag in the task row | Dead | Only folio's click-anywhere menu close fires, same as blank space |
| folio | "M" assignee avatar in the task row | Dead | Same |
| Zenith | `#Security`, `#Executive` topic tags | Dead | Same pattern as the known priority tags (also re-verified dead) |
| Zenith | Assignee avatars in task rows ("DK", "ER") | Dead | The sidebar "David Kim" entry is a working filter; the row avatar is not |
| Zenith | "PRO" badge in the header | Dead | Minor |
| folio | Board view toggle | **Works** (switches to columns) | False "dead" from a harness bug, now fixed (below) |

So 3 of the 4 groups hold (date chip, tags, avatars); the Board toggle does not.

## What a detector can see

Each probe is a measurement with `action: "probe"`, `coords`, `target` (the model's label),
`sig_before`/`sig_after`, and a `probe` block: `responded`, `url_changed`, `page_changed`,
`visibly_changed`, `why` (what made it look clickable). A dead affordance is
`action == "probe"` with `sig_before == sig_after`. All of Jay's detectors filter on
click/scroll/back, so probe steps change none of their current output (report_builder tests pass).

Limits:
- **A wrong destination looks like success.** The Metric chevron is logged as `responded`. Catching it
  needs a judgment call (did the click do what the element suggested?), not a signature check.
- **Selection is the bottleneck, not detection.** Every known defect the model picked was
  logged correctly. Five of seven were never picked, because the model chose other tag-like
  elements first, or the defect was not on the final screen. Metric's task ends on the order
  popup, so only one re-plan reached the dashboard.
- **Selection varies run to run.** folio's avatar was picked on one run and not the next.
- **`target` is the model's guess.** Treat it as a hint and use `coords` plus the screenshot.
- **Probes have side effects.** A reload does not undo saved state, so Zenith's theme toggle
  left the page in dark mode for the next probe.

## Changes made while testing (agent side)

- After a reload the harness still thought a dropdown list was open, so the next click only
  "closed" it and never reached the page. That made folio's Board toggle look dead. The browser
  now forgets the drawn list whenever a new document loads.

- Restoring a screen with Escape could not undo toggles or filters, so every working probe forced
  a re-plan and runs stopped at 3 probes. Now the harness reloads the page.
- A pixel-only check missed a small panel that pushed content down, and the next probe clicked
  where a link used to be (a false "dead"). The restore check now also compares the page fingerprint.
- The first prompt asked for the "most clickable-looking" elements, and the model picked labeled
  buttons and nav links, which nearly always work. It now asks for tags, chevrons, avatars,
  unlabeled icons and styled cards first. The list was written knowing the known defect types,
  so the hit rate above may be optimistic for other defect types.

## Blind test: Pulse (Claude Code) and Juniper (Codex)

No defects were named for these sites before the run. Runs: Pulse `20261205T011554Z`
(Export report), Juniper `20261205T011628Z` (View Reviews of Shop). The answer key comes from a
script that clicks every visible element on the same final screen that is styled like a control
(pill, badge, avatar, icon, card, pointer cursor) and records whether anything happens. No model is involved.
Whether a dead element "looks clickable" is my call below and needs a human check.

| Site | Probe | Probe said | Answer key |
|---|---|---|---|
| Pulse | Theme toggle | responded | Works |
| Pulse | Region filter | responded | Works (native dropdown) |
| Pulse | Channel filter | responded | Works (native dropdown) |
| Pulse | "Strong growth" badge | dead | Dead |
| Pulse | Table view toggle | responded | Works |
| Juniper | "AM" reviewer avatar | dead | Dead |
| Juniper | "JT" reviewer avatar | dead | Dead |
| Juniper | "SR" reviewer avatar | dead | Dead |
| Juniper | "Meet us around the corner" link | responded | Works |
| Juniper | Review card | dead | Dead |

**Verdicts: 10 of 10 correct.** Dead elements on those screens that plausibly look clickable:

| Site | Pattern | Probe found it? |
|---|---|---|
| Pulse | "Strong growth" badge | Yes |
| Pulse | KPI cards (revenue, orders, AOV, units) with sparklines, none open anything | No |
| Pulse | Logo (no home link) | No |
| Juniper | Reviewer avatars | Yes |
| Juniper | Review cards (weak: plain bordered boxes) | Yes |

**Found 3 of 5 patterns.** Not counted: six small decorative icons in the Pulse summary,
which don't look clickable.

What this says about generalizing:
- Once the probe clicks something, its dead or working verdict held on all 10 blind probes.
  The one wrong verdict overall was the harness bug, now fixed.
- Selection is still the weak part. On Juniper, 3 of 5 probes went to three identical avatars.
  Pulse's KPI cards were never picked even though the prompt lists cards. Asking for one element
  per kind would free probes for other patterns. I have not made that change, so these blind
  numbers stay clean.
- On Pulse the harness's download notice covers the top-right corner where the theme toggle
  sits. The click still reached the page, but the model labeled something it could not see well.

## Known limitations (from the reproducibility run)

Left unfixed so run 1 and run 2 stay comparable; see `reproducibility.md`.

- `mailto:` links read as dead. They open an outside mail app, which a headless browser never shows.
- When a probe's effect survives a reload (a closed popup, a wishlist heart, a saved filter), every
  probe forces a re-plan and the 3-plan limit stops the probe early (AETHER 3 probes, Pulse 4).
