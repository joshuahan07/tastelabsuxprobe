# Detector flags vs. what a person sees

One row per agent run. "Flagged" is what `report_builder` reported. "Seen by eye" is what I
found by reading the step screenshots. The gap column is the point of this file: real UX
problems the detectors missed, and detector flags that came from the agent rather than the site.

Agent: gemini-3.6-flash, screenshots only, 1280x720.

| Site | Task | Agent result | Flagged | Seen by eye | Gap |
|---|---|---|---|---|---|
| ecommerce / antigravity (AETHER) | Purchase an Item | Correct, order AET-175007 | Nothing (12 clicks vs 15 for the human) | Search plus Enter shows no visible results above the fold (seen on 2 runs; the agent gave up on search and browsed by category). Logo wraps to "AET / HER" at 1280px. Jeans product photo shows a woman in a red dress. | **Missed: 3.** The search problem is a discoverability failure, but typing into the box counts as a state change, so nothing flags it. Wrong product photo and broken logo are visual and out of scope for every detector. |
