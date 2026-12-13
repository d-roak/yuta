# App Verification

`yuta verify-app` runs this repository's Python controls in `control-app.py`.

## Setup

1. Copy `config.example.json` to `config.json`.
2. Fill every field with local development details.
3. Run `yuta verify-app doctor`.
4. Reuse the app's existing browser, simulator, or CDP driver. Do not add a driver until the app needs it.

## Contract

Commands print JSON. Unknown commands and unsupported origins fail. Extend the template only after adding a Feature Map entry and a seam test.

Run the app's verification tests with `yuta verify-app test`.

## Feature Map

Start at `references/features/README.md`. It is the concise user-facing map of application behavior and runnable controls.
