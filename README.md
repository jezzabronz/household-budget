# Household budget

A small self-hosted budget: what's free to spend today, after bills, funds and pay that has to last.

## Install

1. Make a folder on the server with `docker-compose.yml` and `env.example` from here. (Using a reverse proxy? See [below](#behind-a-reverse-proxy).)
2. Copy `env.example` to `.env`. Set a PIN and your time zone.
3. Run `mkdir -p data && docker compose up -d`.
4. Open `http://<server>:8099` and fill in the setup form.

Each household needs its own copy of the folder, with its own `BUDGET_PORT`.

There are two compose files. Use one:

| File | Use it when |
|---|---|
| `docker-compose.yml` | You open the budget on your home network |
| `docker-compose.proxy.yml` | You already run a reverse proxy in Docker and want https and your own web address |

## Settings

These go in `.env`. After changing one, run `docker compose up -d`.

| Setting | Default | What it does |
|---|---|---|
| `BUDGET_PIN` | none | The first PIN, 4 to 12 digits. Only used on the first start; after that, change it in the app's Settings. |
| `TZ` | `UTC` | Your time zone, such as `Pacific/Auckland`. Sets the date used for daily backups. |
| `BUDGET_PORT` | `8099` | The port on the server. |
| `BUDGET_NAME` | `Budget` | The name under the icon when it's installed on a phone. |
| `BUDGET_UID`, `BUDGET_GID` | `1000` | The user and group that own `data/`. Run `id` to see yours. |
| `BUDGET_TRUST_PROXY` | off | `1` counts wrong PINs per visitor, using the `X-Real-IP` address your proxy sends. Already on in the proxy file. |
| `BUDGET_PASSWORD` | none | Use a browser password box instead of a PIN. |
| `BUDGET_NO_PASSWORD` | off | `1` lets it run without a PIN, so anyone who can reach it can open it. Never use it on the internet. |
| `PROXY_NETWORK` | none | Proxy file only: the Docker network your proxy is on. |
| `BUDGET_CONTAINER` | `household-budget` | Proxy file only: the container name your proxy uses. |

It won't start without a PIN or password unless `BUDGET_NO_PASSWORD=1`.

Currency, pays, bills, the credit card and the mortgage page are set in the app, not here.

## Behind a reverse proxy

1. Save `docker-compose.proxy.yml` as `docker-compose.yml`.
2. In `.env`, set `BUDGET_PIN` (6 digits or more) and `PROXY_NETWORK`.
3. Run `mkdir -p data && docker compose up -d`.
4. Point your proxy at `http://household-budget:8099` (or your `BUDGET_CONTAINER` name).

The proxy must send `X-Real-IP` (the visitor's address) and `X-Forwarded-Proto` (so the sign-in cookie is https only). For SWAG, `proxy.conf` does both. Save this as `proxy-confs/budget.subdomain.conf`, then restart SWAG:

```nginx
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name budget.*;
    include /config/nginx/ssl.conf;

    location / {
        include /config/nginx/proxy.conf;
        include /config/nginx/resolver.conf;
        set $upstream_app household-budget;
        set $upstream_port 8099;
        set $upstream_proto http;
        proxy_pass $upstream_proto://$upstream_app:$upstream_port;
    }
}
```

The proxy file also opens the port at home, where someone could fake `X-Real-IP` to get more PIN guesses. The limit of 100 wrong tries a day still applies. Delete the `ports:` lines if you don't need it.

## Upgrade

1. Copy `data/` somewhere safe.
2. Change the version at the end of the `image:` line in `docker-compose.yml`.
3. Run `docker compose pull && docker compose up -d`.

Or use `:latest` instead of a number. Then you skip step 2, and step 3 always gets the newest release. To go back from `:latest`, put a version number in its place.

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

To release, push a tag such as `v1.0.1`. GitHub runs the tests, then publishes the image with that version and as `latest`.
