# What the agent says in its reasoning, and the strict mode experiment

Every step in a run log has a `model_reasoning` field: the model's one-sentence account of what
it is doing and why. Nothing in the pipeline reads it. The detectors read only actions and
screen signatures, and the expectation check reads the step list and screenshots.

## Does the reasoning already report failures?

Read by hand, no API calls. Covers the 24 logs from the two 12-site runs (run 1
`20261205T0141`–`0153`, run 2 `20261205T0224`–`0238`), plus a keyword search over all 43 logs in
`reports/`. Counted: task steps where the model says a path failed or that it is switching approach.

| | Runs | Site | What the log shows |
|---|---|---|---|
| States the failure and the switch | **1 of 24** | AETHER, run 2 | Step 3: "Search didn't submit/navigate, so I will navigate to the Trousers section" |
| Hunts for a result, never says it failed | 1 | AETHER, run 1 | Step 3: "Scrolling down to see if search results or product listings are visible below the hero image" |
| Corrects its own mistake | 1 | folio, run 1 | Re-clicks Save "at correct 0-1000 normalized coordinates". Agent error, not the site |
| Redoes a step and says nothing | 1 | Duebook, run 1 | Its own misclick; see below |
| Nothing of the kind | 20 | | |

Across all 43 logs the keyword search finds 2 explicit cases, both AETHER's search (the Dec 2 run
`20261202T035701Z` and run 2 above). No other site has one.

**What this means:**
- When the agent's own path breaks, it sometimes says so. It said so on AETHER 2 of 3 times, and
  nothing reads that text, so it never became a finding. Reading it is free.
- It is not a general defect detector. Of the 7 gaps the expectation check found on 6 sites,
  the reasoning mentions 1 (AETHER search). FORM's missing payment step, Zenith's silent
  defaults, Pulse's export count and Aura's clipped tabs never appear in it, because the agent
  never ran into them head-on. It just kept going.
- **The model also redoes steps without saying why.** On Duebook run 1 the first "Add task"
  closed the dialog and the Upcoming view still showed 0 tasks. The agent opened the dialog
  again and re-added the task without comment. **This was the agent's own misclick, not the
  site.** It clicked at (671, 684), on the dimmed backdrop just below the dialog. The Add task
  button is at about (859, 642). A backdrop click closes the dialog and discards what was typed,
  which is ordinary modal behaviour.

  Rerun three times on Dec 7 (`20261207T024645Z`, `024729Z`, `024819Z`): the first Add task
  saved the task in 2 of 3 runs. In the third, the model aimed at the same wrong spot
  (671, 685), but a Type dropdown was open, so the click only closed the list, and the agent
  then clicked the real button. So the first Add task failed to add anything in 1 of 5 runs in
  total (the original), and the cause was the click position, not the site.

## Strict mode (tried and removed)

Idea: tell the model that when the obvious path to part of the task fails, it should log a
structured `abandoned` record (goal, what it tried, what happened, what it will do instead)
before working around it, and still finish the task. Built on a branch behind `--strict`, run
once each on three ecommerce sites (Dec 7, 2026 UTC), then deleted because it found nothing new.

| Site | Abandoned records | Real defect? |
|---|---|---|
| AETHER | 1: search showed no results, switched to the Trousers menu | Yes, the known search defect. Already caught by the expectation check on both runs and stated in the reasoning on 2 of 3 earlier runs |
| Halden (control) | 1: "Add to bag" opened an empty bag, re-added | **No.** The agent's click landed on the quantity "+" next to Add to bag (x=808), so the bag really was empty. Agent error |
| FORM | 0 | Missed the checkout with no payment step. The agent never tries a payment path that fails, so there is nothing to abandon |

All three tasks completed. The AETHER run took 44 steps instead of 16 to 17 because the agent
typed into the wrong checkout fields about 10 times; strict mode correctly did not report that,
since the site was not at fault.

**Why the expectation check is the better design.** The Halden false positive came from the
agent's own misclick. Strict mode records friction but cannot say whose fault it was. The
expectation check gives every gap a `cause` (site, agent or unclear), and only `site` gaps count
as findings, so a misclick like this one is filtered out. It also reviews the whole run
afterwards with the screenshots, which is how it catches things the agent never noticed,
like FORM's missing payment step.

Strict mode is not in the repository. It was about 100 lines across `agent/models.py`,
`agent/loop.py` and `run_test.py`, removed before merging.
