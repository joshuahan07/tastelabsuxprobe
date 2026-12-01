# Metric business dashboard

A complete, dependency-free dashboard in `dist/`. All project files are contained in this directory.

## Open locally

Open `dist/index.html` in a browser, or serve it:

```sh
python3 -m http.server 4186 --bind 127.0.0.1 --directory dist
```

Then visit `http://localhost:4186`. There is no build or installation step.

## Features

- Overview, Revenue, Orders, Products, Customers, Reports, and Settings views
- Consistent metrics for revenue, orders, units sold, and average order value
- Interactive SVG revenue/order/unit chart with keyboard-accessible points
- Channel revenue chart, product rankings, revenue target, and derived performance summary
- 7/30/90-day filters and validated custom ranges, with equal-length prior-period comparisons
- Search, status filters, sorting, pagination, order details, and status editing
- Validated order creation, including quantity, unit price, channel, and date
- CSV summaries/orders/products, JSON backup, validated JSON import, and sample-data restore
- Responsive sidebar, mobile layouts, accessible forms/dialogs, and reduced-motion support

## Data

The initial workspace contains 4,351 fictional orders over 180 days ending October 31, 2026. Sample data is explicitly labeled. Revenue includes only Paid and Shipped orders. Pending and Refunded orders are excluded. Average order value uses recognized orders. All amounts are USD; tax, shipping, and partial refunds are not modeled.

Settings, imported data, and order changes persist in this browser's localStorage. This is not a shared backend or a live commerce integration. Export a JSON backup to move data between browsers. Import supports the six product IDs in the downloadable format guide and replaces the current dataset only after confirmation. No customer messages or payments are sent.

Google Fonts is the only external presentation dependency; system font fallbacks are included. Charts, icons, data, and app logic run locally without external libraries.

## Verification

```sh
node --check dist/data.js
node --check dist/app.js
node --test tests/data.test.cjs
```

Eight automated tests cover revenue definitions, zero-data handling, date boundaries, prior-period comparisons, sample-data validity, cross-view reconciliation, chart bucket conservation, filters/sorting, import validation, and CSV escaping.

Browser layout and interaction testing could not run in the current environment: binding a local server was denied and the computer-use tool reported no browser connection.

## Deployment

A Sites project is registered and identified in `.openai/hosting.json`. The publishing attempt failed before source upload because this environment could not resolve `git.chatgpt-team.site`. No deployment or live URL has been verified.

Resume the Sites workflow from this directory using fresh credentials for the existing project. Do not register a duplicate. The deployable static directory is `dist`; there is no build command. `outputs/dashboard-static.tar.gz` contains the static output and hosting manifest for portability, but is not a source-verified publication package.
