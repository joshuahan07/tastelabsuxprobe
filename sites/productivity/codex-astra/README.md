# Folio

A responsive to-do workspace built with dependency-free HTML, CSS, and JavaScript. All project work is contained in this directory.

Open `dist/index.html` in a browser. For a hosted environment, serve `dist` as a static website.

## Features

- Add, edit, delete, undo deletion, and complete tasks.
- Deadlines, priorities, notes, projects, and assignee labels.
- List and board displays; Today, Upcoming, Assigned, Completed, and Overdue views.
- Search, priority filtering, and deadline/priority/creation sorting.
- Local browser persistence, JSON backup export, validated backup import.
- In-app reminder inbox and optional browser notifications.
- Responsive navigation and layouts, keyboard-accessible dialogs, reduced-motion support.
- Optional, clearly marked example tasks; empty workspace by default.

Assignees are tracking labels, not collaborative accounts. Data is saved only in the current browser and origin; use export/import to move between devices or from local preview to deployment. Reminders are checked every 30 seconds while open and when returning to the app. Closing the app stops reminders; missed reminders are collected when it is reopened. Browser notifications require permission and browser support, generally on HTTPS or localhost. In-app reminders work without notification permission.

## Verification

Run `node --check dist/app.js` and `node test.cjs`.

Tests passed for task creation, required deadline validation for reminders, editing, completion, deletion/undo, assignment filtering, searching, priority filtering, board markup, local persistence, backup validation, reminder delivery and deduplication, example cleanup, and text escaping. These are simulated DOM logic tests, not browser end-to-end tests.

Visual desktop/mobile verification could not run: the environment rejected binding a local preview server with `Operation not permitted`.

## Deployment status

Registration succeeded. The existing Site ID is persisted in `.openai/hosting.json`.

Source synchronization failed because the environment could not resolve `git.chatgpt-team.site`. No version has been deployed and no live URL is verified. Resume the Sites synchronization/package/deploy workflow using the recorded project ID when network access becomes available; do not create another Site.
