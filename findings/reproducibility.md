# Reproducibility: run 1 vs run 2

Same tasks, same criteria, same probe prompt, same code. Run 2 used `--expect --probe` on all 12
sites, Dec 5, 2026 UTC (runs `20261205T0224`–`0238`). I hashed `agent/*.py`, `tasks/*/*.yaml` and
`run_test.py` before and after run 2; the hashes match. Both runs are in `reports/`.

Run 1 for the expectation check is the 12-site run (`20261205T0141`–`0153`). Run 1 for the probe
exists for only 5 sites (Zenith, Metric, folio from the first probe test; Pulse, Juniper from the
blind test). **Caveat:** the Zenith, Metric and folio probe runs came before the stale-dropdown fix
in `agent/browser.py`. The code differs slightly from run 2 for those three; Pulse and Juniper ran on
the same code.

## Per site

| Site | Run 1 | Run 2 | Agree? |
|---|---|---|---|
| AETHER | Done (16 steps). Gap: search results out of view | Done (17). Same gap | Yes |
| Halden | Done (36). Clean | Done (36). Clean | Yes |
| FORM | Done (25). Gaps: no payment step; confirmation lacks items | Done (24). Same 2 gaps | Yes on gaps. Search criterion went `met` to `not_exercised` (FORM never searched in either run) |
| Duebook | Done (8). Clean | Done (4). Clean | Yes |
| Zenith | Done (4). Gap: silent due date and priority | Done (4). Same gap | Yes |
| folio | Done (10). Clean | Done (6). Clean | Yes |
| Ninebark | Done (1). Gap: address has no city | Done (1). **Clean** | **No** |
| Juniper | Done (1). Clean | Done (1). Clean | Yes |
| Aura | Done (3). Gap: category tabs clipped | Done (5). Same gap | Yes |
| Pulse | Done (1). Gap: export count 1,765 vs 1,644 | Done (1). Same gap | Yes |
| Apex | Done (1). Clean | Done (1). Clean | Yes |
| Metric | Done (3). Clean | Done (3). Clean | Yes |

- **Task completion: 12 of 12 both times.** Step counts vary (Duebook 8 vs 4, folio 10 vs 6),
  because the agent took fewer detours on run 2.
- **Expectation gaps: 6 of 7 reproduced.** Every per-criterion verdict matched on 10 of 12 sites.
- **Both disagreements are on criteria already flagged as badly worded**
  (`expectation_check.md`, "Criteria that look badly worded"):
  - **Ninebark:** run 1 said `not_met` ("omits the city"); run 2 said `met` ("418 ALDER STREET along
    with RIVERSIDE DISTRICT"). Both runs were one click to the same screen. The model judged the same
    evidence differently, so this gap should not be counted until a person decides the criterion.
  - **FORM:** the compound search criterion. No effect on gaps.

## Probe, where both runs exist

Elements are matched by position and label.

| Site | Picked in both | Verdicts on those | Run 1 only | Run 2 only |
|---|---|---|---|---|
| Zenith | #Executive tag (dead), theme toggle (works) | 2 of 2 agree | #Security tag (dead), David row avatar (dead), PRO badge (dead) | Active and Overdue filter chips (work), a different row avatar (dead) |
| Metric | Profile avatar (dead), bell (works), date range chip (dead) | 3 of 3 | Close-modal (works), workspace chevron (works) | Status dropdown (works), sort dropdown (works) |
| folio | Medium tag (dead), row avatar (dead), options icon (works), priority filter (works) | 4 of 4 | Board toggle (logged dead: the harness bug, fixed since) | Top-right profile avatar (dead) |
| Pulse | Strong growth badge (dead), region filter (works), theme toggle (works) | 3 of 3 | Channel filter, Table toggle (work) | 7D filter (works). Only 4 probes, see below |
| Juniper | All 5 identical | 5 of 5 | | |

- **Verdicts: 17 of 17 overlapping elements agree.**
- **Picks: 17 of 25 run 1 probes were picked again** (Juniper 5/5, folio 4/5, Metric 3/5, Pulse
  3/5, Zenith 2/5).
- **The set of dead findings is stable by pattern, not by element.** Zenith's dead topic tags and row
  avatars show up both times, but as different tags and avatars. Metric, Pulse and Juniper find
  exactly the same dead elements. folio finds the same two plus its profile avatar, which the
  discarded first run had also found.

## Known limitations

Found by run 2. Left unfixed on purpose: changing the code now would break the
"unchanged code between runs" condition this comparison depends on.

1. **`mailto:` links read as dead.** Ninebark's "Open in mail app" is
   `<a href="mailto:hello@ninebark.coffee">`. It opens an outside mail app, which a headless browser
   never shows, so the probe logged it dead. This is a measurement gap like downloads were. It is a
   false finding.
2. **The probe runs out of planning calls when a click's effect survives a reload.** AETHER got 3
   probes and Pulse 4, not 5. Closing an order popup, a wishlist heart and Pulse's 7D filter each
   leave state that a reload doesn't undo, so every probe forced a re-plan until the 3-plan limit.
3. **Unverified dead elements on the 7 sites probed for the first time:** Halden product thumbnail;
   Duebook "Done this week" and "Overdue" summary cards; Ninebark map pin; Aura "OUR CRAFT" badge;
   Apex "Live Sync", "COMMAND CENTER" and "Business Health" badges. These have one run each and
   no hand check yet, so they are not findings.
