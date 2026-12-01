# FORM clothing store

A responsive, buildless storefront. All implementation lives in this folder.

## Run

```sh
python3 -m http.server 4173 --directory dist
```

Open http://localhost:4173. No package installation or build is required.

## Features

- Eight products with photos, prices, categories and size selection
- Category filtering, text search and price/name sorting
- Persistent cart, quantity controls, item removal and shipping calculations
- Validated US shipping form and demo order confirmation
- Responsive desktop/mobile layouts and keyboard-accessible dialogs

Checkout is a demo: there is no payment processor, backend order storage, fulfillment or email delivery. Newsletter submission is also a clearly labeled demo. Photos and fonts load from Unsplash and Google Fonts.

## Verify

```sh
node --check dist/app.js
node --test tests/store.test.cjs
```

Five logic tests pass, covering filtering/sorting, required sizes, saved cart, totals/shipping, removal, demo checkout and invalid saved data. Tests use a minimal DOM stub; they do not replace browser testing.

## Deployment status

A Sites project has been registered and its ID is preserved in `.openai/hosting.json`. Deployment did not complete: this execution environment could not resolve `git.chatgpt-team.site`. No live URL has been verified. Local browser preview was also unavailable because binding an HTTP server was denied.

Resume the Sites source workflow from this directory with fresh write credentials for the existing project, then package and deploy the static `dist` directory. Do not create another Site. Connect a real payment provider and order backend before accepting real purchases.
