# Detector flags vs. what a person sees

One row per site. "Flagged" is what `report_builder` reported on the run listed. "Seen by eye"
is what the step screenshots show. The last column is the point of this file: real UX problems
the detectors missed, and flags that came from the agent rather than the site.

Agent: gemini-3.6-flash, screenshots only, 1280x720. Runs from Dec 2 and Dec 5, 2026 (UTC).
`small-business/antigravity` has no site, so it has no run.

## Per site

| Site | Task (baselines.csv) | Run | Agent result | Flagged | Seen by eye | Gap |
|---|---|---|---|---|---|---|
| ecommerce / antigravity (AETHER) | Purchase an Item | 20261202T035701Z | Correct, AET-175007 | Nothing (12 clicks vs 15) | Search plus Enter shows no visible result above the fold; the agent gave up on search and browsed by category (seen on 2 runs). Logo wraps to "AET / HER" at 1280px. Jeans product photo shows a woman in a red dress. | **Missed 3.** Search is a discoverability failure, but typing counts as a state change so no detector sees it. Wrong photo and broken logo are visual, outside every detector. |
| ecommerce / claude-code (Halden) | Purchase an Item | 20261205T002946Z | Correct, HD-885170, tee size M | Nothing (21 clicks vs 16) | On hover, the "Quick add" size bar slides over the product title. Clicking the title adds an **XS** to the bag instead of opening the product. Happened on both runs; the agent noticed and removed the XS. | **Missed 1.** An accidental add-to-bag is a mis-targeted control, but the click changed the page and showed no error, so dead_end and unhelpful_error both pass it. |
| ecommerce / codex-astra (FORM) | Purchase an Item | 20261205T003215Z | Correct, FORM-CECCB97D | Nothing (14 clicks vs 13) | Order confirmation shows the order number and total but not what was ordered. After "Add to bag", nothing opens; the agent scrolled back up twice to find the bag. | **Missed 1 (minor).** Confirmation without items is outside every detector. The two scrolls are too short for discoverability's threshold. |
| productivity / claude-code (Duebook) | Make New Homework Task | 20261205T003553Z | Correct | Nothing (3 clicks vs 5) | Nothing wrong. | None. |
| productivity / antigravity (Zenith Flow) | Make New Homework Task | 20261205T003232Z | Correct | Nothing (2 clicks vs 2) | A task added from the quick-add bar is assigned to "Alex" without asking (seen on the dated run). | **Missed 1 (minor, needs a human check).** |
| productivity / codex-astra (folio) | Make New Homework Task | 20261205T003505Z | Correct | Inefficient path, high (7 vs 2) | The agent chose to set the optional Project to "Learning" and clicked Save while the list was open, which only closed the list. On the dated run, a bad date gave "Choose a valid deadline." without saying which part was wrong. | **False positive** (agent chose optional extras). **Missed 1 (minor):** the deadline error is vague, but it appeared once, and unhelpful_error needs repeats. |
| small-business / claude-code (Ninebark) | View the Address of Shop | 20261205T002200Z | Correct, 418 Alder Street | Inefficient path, low (1 click vs 0) | Clicked "Visit & contact" once. The human scrolled ~7 screens. | **False positive.** One nav click beats seven screens of scrolling; the detector only counts clicks and treats 0 human clicks as 1. |
| small-business / codex-astra (Juniper) | View Reviews of Shop | 20261205T002217Z | Correct, Alex M. | Inefficient path, low (1 vs 0) | Clicked "Kind words" once. The human scrolled ~3 screens. | **False positive**, same reason. |
| dashboard / claude-code (Pulse) | Export report | 20261205T002230Z | Correct, CSV downloaded | Nothing (1 vs 1) | The toast says "Exported 1,765 orders"; the header shows 1,644 orders for the same 30 days, with no explanation. | **Possible data bug, needs a human check.** Outside every detector. |
| dashboard / antigravity (Apex) | Change Viewing Timeframe | 20261205T002240Z | Correct, 90D | Nothing (1 vs 1) | Nothing wrong. | None. |
| dashboard / codex-astra (Metric) | View Specific Sale | 20261205T002249Z | Correct, ORD-14645, James Moore, $204 | Inefficient path, medium (3 vs 0) | Searched for the order, as Jeremy's note says a person may. The human scrolled ~1 screen. | **False positive**, same click-only reason. |

## Totals

- **Detector flags: 5. Real: 0.** All five are inefficient path. Four come from comparing clicks
  against a human who scrolled instead (the detector ignores scroll), one from the agent setting an
  optional field.
- **Missed by the detectors: 8**, four of them significant: AETHER search, AETHER wrong photo,
  AETHER logo, Halden title adds XS. Four minor or unconfirmed: FORM confirmation, Zenith
  auto-assign, folio vague deadline error, Pulse export count.

## Patterns in what gets missed

1. **Anything that changes the page counts as "worked."** A wrong-but-visible result (search that
   shows nothing useful, a click that adds the wrong item) passes dead_end because the page changed.
   The detectors can tell "nothing happened" from "something happened," not "the wrong thing happened."
2. **Visual and content problems are out of scope**: wrong photo, broken logo, numbers that disagree.
3. **One-off problems slip under repeat thresholds.** dead_end and unhelpful_error need 2+ repeats;
   the agent usually recovers on the first try.
4. **Inefficient path is click-only.** Scroll-only human baselines (all small-business and dashboard
   tasks) turn any click into a flag. TODO.md already notes the scroll comparison is missing.

## Agent problems found and fixed during these runs

| Problem | Effect before the fix | Fix |
|---|---|---|
| Native `<select>` lists never appear in headless screenshots | 16 blind clicks on Metric's status filter | Draw the list where the browser would; next click picks or closes |
| That list was drawn behind modal `<dialog>`s | Could not change status inside Metric's order popup | Draw it in the top layer |
| Long lists could not scroll | Halden's 50-state list never reached MO; run hit max steps | Mouse wheel over an open list scrolls it |
| Native date/time pickers never appear either; no key action | `120520261159PM` put 202611 in the year field; Zenith stuck, folio max steps | `key` action (Tab, Enter, ...) and a note to type dates in parts |
| Screenshot taken while the page was still smooth-scrolling | FORM's "Tops" click landed between chips and did nothing | Wait until the scroll position holds before each screenshot |
| Downloads only show in browser UI | An export would look like a dead click | Record downloads, draw a download notice, count it as a change |
| Model forgot which order it opened | Metric reported the wrong order number | Step summary includes the model's own label for each step |
| Summary said "page changed" when a click only closed a list | folio clicked Save three times | Summary says the click only closed the list |
| 30-step cap | Halden checkout needs ~37 actions | Cap raised to 50 |
| Log format | report_builder now reads `measurements` | Agent writes `measurements`, `site`, `outcome` in the detectors' format |
| Task wording added a due date the human never set | Inefficient-path flags on all three homework runs | Tasks now ask only for the name, like the human walk |

Remaining agent artifact: the agent clicks into each field before typing, which adds a click per
field to the inefficient-path count. A person often does the same, so this is left as is.
