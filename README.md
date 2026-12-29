# Household budget

A small self-hosted budget: what's free to spend today, after bills, funds and pay that has to last.

## Install

1. Make a folder on the server with `docker-compose.yml` and `env.example` from here.
2. Copy `env.example` to `.env`. Set a PIN and your time zone.
3. Run `mkdir -p data && docker compose up -d`.
4. Open `http://<server>:8099` and fill in the setup form.

Each household needs its own copy of the folder, with its own `BUDGET_PORT`.

## Upgrade

1. Copy `data/` somewhere safe.
2. Change the version at the end of the `image:` line in `docker-compose.yml`.
3. Run `docker compose pull && docker compose up -d`.

To go back, put the old version number back and do step 3 again. If the budget doesn't look right, also put back your copy of `data/`.

## What you can change

- Any number of pays: weekly, fortnightly, twice monthly, monthly, or every N days, weeks, months or years.
- How each pay is used: spread until next payday, spread weekly over the year (monthly pay x 12 / 365 x 7), a weekly amount you choose, or all at once.
- Bills and funds at any of those frequencies (except twice monthly: add two bills instead).
- Currency, week start, and whether amounts show weekly, fortnightly or monthly.
- The credit card and mortgage page are optional.

## PIN

- Change it, lock a device or turn it off in Settings. Changing it locks every other device.
- After 5 wrong tries there's a wait of 30 seconds, doubling up to 15 minutes. After 100 wrong tries in a day by anyone, no new device can unlock until the next day. Unlocked devices carry on.
- Forgotten it? Put a new `BUDGET_PIN` in `.env`, delete `data/auth.json` and run `docker compose up -d --force-recreate`.

## Install on a phone

- iPhone: open it in Safari, tap Share, then Add to Home Screen.
- Android: open it in Chrome, then use Settings > Install in the budget. This needs an https address.
- It needs to reach the server to work. No budget data is stored on the phone.

## Data

- Live data: `data/budget.json` and `data/mortgage.json`
- Daily copies: `data/backups/` (the last 60 days with changes)
- To go back to a copy: `docker compose stop`, copy it over the live file, `docker compose start`

The connection is not encrypted, so keep it on your home network or put it behind an HTTPS proxy.

## Development

No build step: `BUDGET_NO_PASSWORD=1 python3 server.py` runs it, with data in `data/`.

Tests need Node, Python and Chromium: `npm ci && npx playwright-core install chromium && npm test`. They use a made-up household (`tests/demo.js`).

To release, push a tag such as `v1.0.1`. GitHub runs the tests, then publishes the image with that version.
