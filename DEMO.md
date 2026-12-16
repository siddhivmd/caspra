# ArcadeOS demo

A pitch demo of play-centre (FEC / arcade) management software, built on the Caspra cashless
backend. Guests get a QR wristband, recharge it at the counter, and tap it at games. The owner
watches revenue live.

**Everything physical is simulated.** There are no readers, scanners, payment gateways or SMS.
Each game has a *mock reader*: the server holds that reader's device secret and signs real HMAC
Device API calls on its behalf (`app/arcade/simulator_mock.py`). Device secrets never reach the
browser. UPI payments are a dummy QR plus a "Mark paid" button.

## Start it

```bash
cp .env.example .env            # first time only; it already sets ARCADE_SIMULATOR_ENABLED=true
docker compose up --build -d    # postgres, redis, migrations, api, worker, beat, web
docker compose exec api python scripts/seed_arcade_demo.py
```

Open **http://localhost:3000**.

- Re-run the seed command the morning of a pitch. It archives the previous demo venue and builds a
  fresh one, so "today" has a realistic day of footfall and the 30-day trends end today. It takes
  about a minute. Add `--dry-run` to preview the numbers without writing.
- Developing the UI instead: `cd web && npm install && npm run dev`, then open
  http://127.0.0.1:5173. Set `VITE_API_PROXY` if the API is not on `127.0.0.1:8000`.

## Demo logins

The login page has one-click buttons for each role. Every account's password is `ArcadeDemo@2026`.

| Role | Email | Sees |
|---|---|---|
| Owner | `owner@arcadeos.demo` | Everything: dashboard, reports, games and pricing, plus the Caspra platform screens |
| Counter staff | `counter@arcadeos.demo` | Counter, game floor, guests |
| Floor staff | `floor@arcadeos.demo` | Game floor only |

## The 5-minute pitch

1. **Owner dashboard (30 s).** Sign in as **Owner**. Today's recharge revenue and play value,
   compared with yesterday. Wristbands running low, the recharges-vs-plays trend (switch 7 and
   30 days to show the weekend peaks), top games, busiest hours and the UPI-heavy payment split.
2. **A family walks in (1 min).** Open **Counter**. Click *New guest*, type a parent's name, a
   mobile number and the child's name. A QR wristband is issued; show the printable preview.
3. **Recharge (1 min).** Pick the **Fun Pack** (₹500 + ₹75 bonus). Choose **UPI**: a QR appears.
   Click **Mark paid**. The receipt shows paid, bonus and new balance.
4. **Play (1.5 min, the star).** Open **Game floor** and click a game, e.g. *Turbo Drift Racer*.
   Scan the band with the webcam (hold the printed or on-screen QR up), or pick the guest from
   the dropdown. Green tick, the price drops off, and the activity feed on the right updates live.
   - Pick a guest with a low balance (the **Low balance** filter on Guests lists them) and play a
     ₹150 VR game: a red **Low balance** appears
     with a top-up offer right at the game. Pay by UPI there and the play goes through.
5. **Guest profile (30 s).** Open **Guests** and the family you created: balance, recharge and
   play history. Refund a play (e.g. "machine jammed") and block a lost band in one click.
6. **Back office (30 s).** Open **Games & pricing**: change a price, close a machine for repairs,
   or take its reader offline (the next swipe there declines as *reader offline*). Then
   **Reports**: daily sales, game-wise revenue, cash/card/UPI split, and **CSV export**.

Talking points: every rupee is a balanced double-entry ledger transaction; bonus credit is booked
as promotion, not sales; every reader request is signed per device, so a request without that reader's own key is rejected.

## Rebranding

Edit `web/src/brand.ts`: product name, tagline, logo letter or image, primary colour, venue name
and the demo login buttons (set `demoLogins: []` to hide them). Then rebuild the web container:
`docker compose up -d --build web`.

## Where the arcade code lives

- `app/arcade/`: models, service, routes, reports and the mock reader, on top of Caspra's
  wallets and ledger (which are unchanged).
- `migrations/versions/`: the arcade migration.
- `scripts/seed_arcade_demo.py`: the demo venue (15 games, about 200 guests, 30 days).
- `web/src/arcade/` and `web/src/pages/arcade/`: the screens.
- `tests/arcade/`: API and simulation tests.

## Known gotchas

- **Camera scanning** needs a secure context. `localhost` works. Opening the demo from another
  device by LAN IP (`http://192.168.x.x:3000`) is not secure, so the browser blocks the camera:
  use the guest dropdown in the scan dialog instead.
- **Port 8000 in use:** if something else on the machine already listens on 8000, the API
  container will not bind. Stop that process or change the `api` port mapping. The web app on
  :3000 talks to the API inside Docker, so it does not need host port 8000.
- The mock reader is a demo tool: the API refuses to start in production with
  `ARCADE_SIMULATOR_ENABLED=true`.

## Licensing

Caspra is licensed under the **AGPL-3.0**. That is fine for a private demo. A commercial product,
or a hosted service offered to venues, must either publish its complete source under the AGPL
(including these arcade changes) or obtain a different licence from the Caspra copyright holders.
Make that licensing decision before selling or hosting this.
