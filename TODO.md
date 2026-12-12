# TODO

Not built yet. Background for each is in the findings doc and `findings/`.

- [ ] Deterministic sweep for probe coverage: click every control-styled element, and use the model only to judge which dead elements a person would have expected to work. The answer-key script from the blind test is the starting point.
- [ ] Fresh browser context between probes instead of a reload, which would also clear saved state.
- [ ] Treat `mailto:` and other external-app links as responsive rather than dead.
- [ ] Split the compound success criteria, and add a bad-input variant of each form task.
- [ ] Run the expectation check two or three times and keep only gaps most runs agree on.
- [ ] Add a mobile viewport pass. Everything so far is 1280px only.
- [ ] Weight defects by severity and frequency per defect type, instead of the current binary defect / not-defect.
- [ ] Recruit users outside the team, give them the tasks without saying what is being measured, and compare what they flag against what the tool finds.

Each of these changes the code, so doing any of them breaks the comparison between the two recorded runs.
