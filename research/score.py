# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas", "pyarrow"]
# ///
"""Score the WATCH rules against a calendar, as docs/validation.md sets out.

uv run research/score.py              # every rule on 2016 to 2022
uv run research/score.py --test RULE  # one rule, once, on 2023 onwards
"""

import os
import sys
from pathlib import Path

import pandas as pd

DATA = Path(os.environ.get("NG_FLOOD_DATA", Path(__file__).parent / "data"))
LEAD = 3
RIVER = 1000
"""Smallest 2-year flood, in m3/s, of the main river of an LGA that is scored."""
RULES = {
    "any": "over_2",
    "main": "main_years",
    "from_100": "over_2_from_100",
    "from_300": "over_2_from_300",
    "from_1000": "over_2_from_1000",
}

signals = pd.read_parquet(DATA / "signals.parquet").query("lead == @LEAD and main_size >= @RIVER")
valid = signals.issued + pd.Timedelta(days=LEAD)
signals["week"] = valid.dt.to_period("W").dt.start_time
warned = signals.groupby(["state", "lga", "pcode", "week"])[list(RULES.values())].max() > 0
warned = warned[signals.groupby(["state", "lga", "pcode", "week"]).size() == 7]
labels = pd.read_parquet(DATA / "labels.parquet")
table = warned.reset_index().merge(labels, on=["pcode", "week"])
table["flood"] = table.label.isin(["flooded", "probable"])
table["dry"] = table.label == "dry"
table["year"], table["season_week"] = table.week.dt.year, table.week.dt.day_of_year // 7


def calendar(seasons: pd.DataFrame, warnings: float) -> pd.Series:
    """How far to warn each LGA-week, 0 to 1, so that the total is `warnings`: the weeks of the
    year that flooded most in the state's other tuning seasons first, ties shared."""
    rates = {}
    for year in seasons.year.unique():
        past = tune[tune.year != year].groupby(["season_week", "state"]).flood.mean().unstack()
        smooth = past.rolling(3, center=True, min_periods=1).mean()
        rates |= {(year, *key): rate for key, rate in smooth.stack().items()}
    keys = zip(seasons.year, seasons.season_week, seasons.state, strict=True)
    rank = pd.Series([rates.get(key, 0) for key in keys], seasons.index)
    size = rank.value_counts().sort_index(ascending=False)
    return rank.map(((warnings - size.cumsum() + size) / size).clip(0, 1))


def measure(seasons: pd.DataFrame, warn: pd.Series) -> tuple[float, float]:
    """Flood weeks caught, and warned weeks of known outcome that were dry, in percent."""
    hits, false = warn[seasons.flood].sum(), warn[seasons.dry].sum()
    return 100 * hits / seasons.flood.sum(), 100 * false / (hits + false)


def compare(seasons: pd.DataFrame, rule: str) -> dict[str, float]:
    warn = seasons[RULES[rule]].astype(float)
    caught, false = measure(seasons, warn)
    rival_caught, rival_false = measure(seasons, calendar(seasons, warn.sum()))
    return {
        "warned": 100 * warn.mean(),
        "checked": warn[seasons.flood | seasons.dry].sum(),
        "caught": caught,
        "calendar caught": rival_caught,
        "gain": caught - rival_caught,
        "false": false,
        "calendar false": rival_false,
    }


tune, test = (table[table.split == split] for split in ("tune", "test"))
if sys.argv[1:2] == ["--test"]:
    seasons, rules = test, [sys.argv[2]]
else:
    seasons, rules = tune, list(RULES)
print(len(seasons), "LGA-weeks,", seasons.flood.sum(), "flood,", seasons.dry.sum(), "dry")
views = {rule: (seasons, rule) for rule in rules}
if len(rules) == 1:
    for year in seasons.year.unique():
        views[f"without {year}"] = seasons[seasons.year != year], rules[0]
    for state, group in seasons.groupby("state"):
        views[state] = group, rules[0]
print(pd.DataFrame({name: compare(*view) for name, view in views.items()}).T.round(1).to_string())
