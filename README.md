# Lifeline 📈

A little worker on the dashboard shows what the bot is doing: working, off the clock, or stopped.

An AI trader that lives on its money. It trades a **paper** (pretend-money) Alpaca account at **real, live market prices**.
The more money it has lost, the smaller it bets. If it ever loses half, it sells everything and stops for good.

## What it does
- **Day trades** (main job): watches the first 15 minutes, then buys stocks that break out of that range
  on unusually heavy volume (a sign of big money moving in), above VWAP, with no bad news. Every trade has a stop loss
  and a 2× profit target. Once a trade is up 1× its risk, the stop moves to breakeven. Everything is sold by 3:50pm.
- **Scans the market** every 30 min for the most-active stocks and biggest movers and adds the best ones to its watchlist.
- **Reads the news** every 10 min (Alpaca's live news feed). With a Claude API key, Claude rates each headline;
  otherwise a keyword check is used. Bad news blocks buys and can trigger an exit.
- **Time Machine**: before every day trade it checks how that exact setup did on that stock over the last
  60 real trading days, and skips setups that have been losing. It also replays the rest of the day 2,000 times
  from the stock's own past candles and shows the odds. Every trade on the dashboard shows what it found.
- **Congress tracker**: each morning it reads new stock-trade disclosures from House members and watches what
  they bought. Their filings arrive up to 45 days late, so it only trades those stocks if its own rules fire.
- **Backtest**: Actions tab → **Backtest** → Run workflow. Replays the strategy on past real days and puts the
  results at `<your site>/backtest.html`, next to what just holding SPY would have done.
- **Rogue mode**: tap **Go rogue** on the dashboard → GitHub opens a pre-filled post → tap **Submit**. Gwolf switches
  within about a minute (or at his next start): ~3% risk per trade, up to 50% in one trade, up to 6% daily loss,
  buys even when the market is weak. Stop losses and the death line stay on. Tap **Back to normal** the same way.
  Only you (the repo owner/members) can flip it. Backtest it first: Actions → Backtest → tick "rogue".
- **Long holds** (optional): near the close it can hold up to 2 ETFs in strong 3-month uptrends, capped at 40% of
  its money, with an 8% stop loss.
- **Safety rules**: ~1% max loss per trade, max 25% in one day trade, stops for the day if down 2%, won't buy when
  the whole market (SPY) is weak, no options, no leverage, no shorting, paper endpoint only.

## Setup (about 15 minutes, works from a phone browser)
1. **Alpaca** — sign up free at alpaca.markets → switch to your **Paper** account → make sure its balance is at least
   $25,000 (it starts at $100,000; the day-trading rule needs $25k). Go to **API Keys** → Generate. Copy the key + secret.
2. **Claude key (optional, recommended)** — console.anthropic.com → API Keys. This costs a small amount per news check.
3. **GitHub** — create a new **public** repo (public so the free dashboard page works; your keys stay secret).
   Upload every file in this folder, keeping `docs/index.html` inside a `docs` folder.
   The `.github` folder is often hidden when uploading: if it's missing, tap **Add file → Create new file**,
   name it `.github/workflows/lifeline.yml` and paste in the contents of that file.
4. **Secrets** — repo **Settings → Secrets and variables → Actions → New repository secret**:
   `ALPACA_KEY`, `ALPACA_SECRET`, and (optional) `ANTHROPIC_API_KEY`.
5. **Dashboard** — **Settings → Pages** → Source: *Deploy from a branch* → `main` / `/docs` → Save.
   Your dashboard will be at `https://<your-username>.github.io/<repo-name>/`.
6. **Start it** — **Actions** tab → enable workflows. It then runs by itself every weekday.
   To test now, tap **Lifeline → Run workflow** (if the market is closed it just says so and stops).

## Reliable start (recommended): free outside timer
GitHub's own schedule often starts runs late or skips them. A free timer at cron-job.org fixes that.
1. GitHub → your profile picture → **Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token**. Resource owner: **Stocklifeline**. Repository access: only `stocklifeline.github.io`.
   Permissions → **Actions: Read and write**. Generate and copy the token.
2. cron-job.org → free account → **Create cronjob**:
   - URL: `https://api.github.com/repos/Stocklifeline/stocklifeline.github.io/actions/workflows/lifeline.yml/dispatches`
   - Schedule: every 30 minutes, Monday–Friday, 9:00am–3:30pm, time zone America/New_York
   - Advanced → Request method **POST**; headers `Authorization: Bearer <your token>` and
     `Accept: application/vnd.github+json`; request body `{"ref":"main"}`
3. Save. Extra starts are harmless: only one copy of the bot runs at a time.

## Live updates every few seconds (optional, free)
GitHub Pages only rebuilds every few minutes. For a dashboard that updates live, the bot can send its numbers to a
free Firebase Realtime Database every 5 seconds and the page listens to it.
1. console.firebase.google.com → **Add project** (name it anything, Analytics off).
2. **Build → Realtime Database → Create database** → pick a US location → *Start in locked mode*.
3. **Rules** tab → replace everything with the rules below → **Publish**:
   ```
   {"rules": {"live": {".read": true, ".write": false}}}
   ```
4. Copy the database address at the top of the **Data** tab (like `https://yourproject-default-rtdb.firebaseio.com`).
5. Gear icon → **Project settings → Service accounts → Database secrets** → Show → copy the secret.
6. Add two GitHub secrets: `FIREBASE_URL` (the address) and `FIREBASE_SECRET` (the secret).

The next time the bot runs, the page shows **● LIVE** and the numbers, open trades, thoughts and the worker update by
themselves. Anyone can read the live numbers (same as the public page); only the bot can write them.

## Run it on a computer instead (optional)
Needs Python 3.11+, nothing to install.
```
export ALPACA_KEY=...  ALPACA_SECRET=...  ANTHROPIC_API_KEY=...
python agent.py            # trades until the close, waits for the open if it's early
python agent.py --status   # how it's doing + rebuild docs/index.html
```

## Tweaking
Everything is in `config.py`: starting money (`LIFELINE`, now $100,000), when it stops for good (`DEATH_LINE`), risk per trade, watchlist,
long holds on/off, etc. To restart it after it stops, delete `state.json`.

## Honest notes
- This is an experiment, not a money machine. Most day-trading strategies lose money after costs over time,
  and paper fills are friendlier than real ones. Run it for months before trusting anything it does.
- Free market data is the IEX feed (real-time, but only part of all trading volume), so volume readings are estimates.
- "What big traders are doing" = unusual volume + most-active/movers scans. No free source shows big funds' trades
  live; their public filings arrive weeks or months later.
- GitHub's scheduled runs can start a few minutes late.
