# Taste Labs UX Probe

Computer-use agent that completes tasks on websites and catalogs UX defects.
WashU GDG × Taste Labs, Fall 2026.

## Core constraint
The model sees ONLY screenshots. Never pass DOM, HTML, accessibility tree,
or element selectors to the model. If it can read element IDs it finds
controls a human never would, which destroys the signal we measure.

## Structure
agent/       the loop (Joshua)
tasks/       YAML task definitions
reports/     run logs, organized by category/model
baselines/   human-walked runs for comparison (Jeremy)
findings/    observations and writeups
docs/        planning doc, prompts, defect categories
sites/       generated websites, by category/model

## Defect categories
dead_end, discoverability_failure, unclear_interaction,
unhelpful_error, inefficient_path

Detection should be deterministic where possible. Reserve model calls
for judgment (e.g. is an error message actually helpful).
