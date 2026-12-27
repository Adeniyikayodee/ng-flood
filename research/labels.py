# /// script
# requires-python = ">=3.11"
# dependencies = ["ng-flood", "pandas", "pyarrow", "shapely>=2.0"]
#
# [tool.uv.sources]
# ng-flood = { path = "..", editable = true }
# ///
"""Build research/data/labels.parquet: whether each LGA flooded in each week from June to
November, from news.parquet and satellite.parquet.

    uv run research/labels.py Kogi Adamawa

flooded: a news report. probable: radar only. dry: radar saw enough land and no flood, and no
report within a week. unknown: anything else, never dry.
"""

import sys
from math import cos, radians

import pandas as pd
from common import DATA, lgas

FLOOD = 0.01
"""Share of judgeable land under water, above the LGA's median from August to October, since a
floodplain is partly wet every year. Set on 2016 to 2022."""
SEEN, JUDGED = 0.6, 0.2
"""Shares of an LGA one pass must see, and be able to judge, to call it dry."""
TEST = 2023
"""First season held out for the final test."""

areas = lgas(sys.argv[1:]).set_index("pcode")
km2 = areas["shape"].map(lambda s: s.area * 111.2**2 * cos(radians(s.centroid.y)))
radar = pd.read_parquet(DATA / "satellite.parquet").query("clear_km2 > 0")
size = radar.pcode.map(km2)
radar["week"] = radar.date.dt.to_period("W")
share = radar.flood_km2 / radar.clear_km2
rains = radar.date.dt.month.between(8, 10) & (radar.date.dt.year < TEST)
usual = radar.pcode.map(share[rains].groupby(radar.pcode).median())
radar["wet"] = share > usual + FLOOD
radar["dry"] = (
    (share <= FLOOD)
    & ~radar.wet
    & (radar.seen_km2 / size > SEEN)
    & (radar.clear_km2 / size > JUDGED)
)

news = pd.read_parquet(DATA / "news.parquet")
news["week"] = [
    list(pd.period_range(a, b, freq="W")) for a, b in zip(news.start, news.end, strict=True)
]
reported = set(news.explode("week")[["pcode", "week"]].itertuples(index=False, name=None))

last = radar.date.max()
weeks = [w for w in pd.period_range("2016-06", last, freq="W") if 6 <= w.start_time.month <= 11]
table = pd.MultiIndex.from_product([areas.index, weeks], names=["pcode", "week"]).to_frame(False)
table = table.join(radar.groupby(["pcode", "week"])[["wet", "dry"]].any(), on=["pcode", "week"])


def label(row) -> str:
    near = [(row.pcode, row.week + i) in reported for i in (-1, 0, 1)]
    if near[1]:
        return "flooded"
    if row.wet is True:
        return "probable"
    return "dry" if row.dry is True and not any(near) else "unknown"


table["label"] = [label(row) for row in table.itertuples()]
table["week"] = table.week.dt.start_time
table["split"] = (table.week.dt.year >= TEST).map({True: "test", False: "tune"})
table[["pcode", "week", "label", "split"]].to_parquet(DATA / "labels.parquet", index=False)
print(table[table.split == "tune"].label.value_counts().to_string())
