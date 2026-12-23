"""Lifeline settings. Change these, not the code."""
import os

# ---------- Keys (set as environment variables / GitHub secrets, never type them here)
ALPACA_KEY = os.environ.get("ALPACA_KEY", "")          # Alpaca PAPER account key
ALPACA_SECRET = os.environ.get("ALPACA_SECRET", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")  # optional: lets Claude judge the news
NEWS_MODEL = "claude-haiku-5-5"
FIREBASE_URL = os.environ.get("FIREBASE_URL", "")        # optional: live dashboard updates every few seconds
FIREBASE_SECRET = os.environ.get("FIREBASE_SECRET", "")

TRADING_URL = "https://paper-api.alpaca.markets"   # paper only; the code refuses anything else
DATA_URL = "https://data.alpaca.markets"

# ---------- Its life
LIFELINE = 100_000       # paper dollars it's born with (the whole default Alpaca paper account)
DEATH_LINE = 0.50        # dies forever if its money falls to 50% of LIFELINE. Set 0.05 for "almost broke".

# ---------- Day trading (all closed by 3:50pm, never held overnight)
DAY_WATCHLIST = [        # ~190 big, heavily traded names and funds (tight prices, lots of volume)
    # index + sector funds
    "SPY", "QQQ", "IWM", "DIA", "XLF", "XLE", "XLK", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC",
    "SMH", "XBI", "KRE", "GLD", "SLV", "TLT", "HYG", "ARKK", "IBIT",
    # tech + chips
    "AAPL", "MSFT", "NVDA", "AMD", "TSLA", "META", "AMZN", "GOOGL", "NFLX", "AVGO", "ORCL", "CRM", "ADBE",
    "INTC", "MU", "QCOM", "TSM", "TXN", "AMAT", "LRCX", "KLAC", "MRVL", "ASML", "ON", "ARM", "SMCI", "DELL",
    "HPQ", "CSCO", "IBM", "ANET", "SNPS", "CDNS", "NOW", "INTU", "ADSK", "WDAY", "TEAM", "PANW", "CRWD", "ZS",
    "FTNT", "OKTA", "NET", "DDOG", "MDB", "SNOW", "PLTR", "SHOP", "UBER", "LYFT", "DASH", "ABNB", "SPOT",
    "PINS", "SNAP", "RBLX", "U", "TTD", "APP", "TWLO", "ZM", "DOCU", "ROKU",
    # money + crypto-linked
    "JPM", "BAC", "GS", "MS", "WFC", "C", "SCHW", "AXP", "V", "MA", "PYPL", "SOFI", "BLK", "AFRM", "UPST",
    "COIN", "HOOD", "MSTR", "MARA", "RIOT", "CLSK",
    # energy + industrial
    "XOM", "CVX", "COP", "OXY", "SLB", "HAL", "BA", "CAT", "DE", "GE", "HON", "LMT", "RTX", "UPS", "FDX",
    # shoppers + travel
    "DIS", "NKE", "WMT", "COST", "TGT", "HD", "LOW", "MCD", "SBUX", "CMG", "KO", "PEP", "PG", "LULU", "DKNG",
    "RIVN", "LCID", "F", "GM", "CCL", "RCL", "AAL", "DAL", "UAL",
    # health
    "LLY", "UNH", "PFE", "MRNA", "JNJ", "ABBV", "MRK", "BMY", "GILD", "AMGN", "CVS", "ISRG", "VRTX", "REGN",
    # phone + cable
    "T", "VZ", "TMUS"]
SCAN_MOVERS = True       # also hunt the day's most-active stocks and biggest movers
MAX_SCANNED = 40         # how many scanned stocks it adds to the watchlist each day
MIN_PRICE = 10           # ignore cheap/penny stocks
OPENING_RANGE_MIN = 15   # watches the first 15 minutes before trading
RISK_PER_TRADE = 0.0075  # a losing trade costs at most ~0.75% of its money
REWARD_RISK = 2.0        # aims to make 2x what it's risking
MAX_POSITION = 0.25      # never puts more than 25% of its money in one day trade
MAX_OPEN_DAY = 4
MAX_DAY_TRADES = 10      # per day
NO_NEW_TRADES_AFTER = "15:00"
FLATTEN_AT = "15:50"
DAILY_LOSS_LIMIT = 0.025 # down 2.5% on day trades -> closes them, done for the day
MIN_RVOL = 1.2           # needs above-normal volume (signs of big money moving the stock)

# ---------- Time Machine (checks the odds before every day trade)
TM_LOOKBACK_DAYS = 60    # past trading sessions it studies for each stock
TM_MIN_SAMPLES = 8       # needs at least this many past signals to judge a stock on its own
TM_MIN_AVG_R = 0.0       # skips a trade if the setup has averaged a loss on that stock (in units of risk)
TM_SIM_RUNS = 2000       # simulated replays of the rest of the day

# ---------- Learning from its own trades
LEARN_LOSS_STREAK = 3        # a stock that loses 3 day trades in a row gets benched
LEARN_MIN_AVG_R = -0.3       # ...or one averaging worse than -0.3R over its last 5 trades
LEARN_BENCH_DAYS = 14        # how long a benched stock sits out
LEARN_HOUR_MIN_TRADES = 10   # an hour of the day needs 10+ trades before it can judge that hour

# ---------- Congress tracker (House members' stock-trade disclosures)
CONGRESS_ENABLED = True
CONGRESS_WATCH_DAYS = 14   # stocks bought by a member and disclosed in the last 14 days get watched
CONGRESS_MAX_WATCH = 3     # at most this many Congress picks added to the day watchlist

# ---------- Budgeting
CASH_RESERVE = 0.10      # always keeps 10% of its money in cash, never invested
DRAWDOWN_HALF_AT = 0.15  # bets shrink when it's down from its best; half size once down 15% from its peak
MAX_CORRELATION = 0.80   # won't hold two day trades in stocks that move almost in lockstep
MIN_TARGET_PCT = 0.005   # skips trades whose target is under 0.5% away (fees/slippage would eat it)

# ---------- Longer holds ("swing"), checked once a day near the close
SWING_ENABLED = True
SWING_WATCHLIST = ["SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "GLD", "TLT"]
SWING_MAX = 0.40         # at most 40% of its money in longer holds
SWING_HOLDINGS = 2
SWING_STOP = 0.08        # sells if a hold falls 8% below what it paid
MOMENTUM_DAYS = 63
TREND_DAYS = 100

# ---------- Rogue mode (flip it with the button on the dashboard)
# Everything above is NORMAL mode. In rogue mode these settings replace them.
# Rogue still has stop losses, no borrowing, and still stops for good at the death line.
ROGUE = {
    "RISK_PER_TRADE": 0.03,      # risks ~3% per trade instead of 1%
    "MAX_POSITION": 0.50,        # up to half its money in one trade
    "MAX_OPEN_DAY": 5,
    "MAX_DAY_TRADES": 15,
    "DAILY_LOSS_LIMIT": 0.06,    # can lose up to 6% in a day before stopping
    "CASH_RESERVE": 0.0,         # no cash cushion
    "MIN_RVOL": 1.0,             # takes breakouts on normal volume too
    "TM_MIN_AVG_R": -0.2,        # takes setups even with slightly losing history
    "NO_NEW_TRADES_AFTER": "15:15",
    "MARKET_FILTER": False,      # buys even when the overall market is weak
    "SWING_MAX": 0.60,
    "DRAWDOWN_HALF_AT": 0.40,    # barely shrinks bets after a dip
}
MARKET_FILTER = True             # normal mode: no buying when SPY is clearly below its daily average
MARKET_FILTER_MARGIN = 0.0025    # "clearly" = more than 0.25% below it
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY", "Stocklifeline/stocklifeline.github.io")
GITHUB_TOKEN = os.environ.get("GH_TOKEN", "")

# ---------- Loop
CHECK_EVERY_SEC = 60
LIVE_EVERY_SEC = 5       # how often the live dashboard gets fresh numbers (needs Firebase)
NEWS_EVERY_MIN = 10
SCAN_EVERY_MIN = 30
STATE_FILE = "state.json"
DASHBOARD_FILE = "docs/index.html"
