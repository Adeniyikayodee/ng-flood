# /// script
# requires-python = ">=3.11"
# dependencies = ["ng-flood", "pandas", "pyarrow", "shapely>=2.0"]
#
# [tool.uv.sources]
# ng-flood = { path = "..", editable = true }
# ///
"""Build research/data/news.parquet: Groundsource flood reports, each in the LGA that holds most
of it. Reports spread over several LGAs are dropped.

    # groundsource.parquet from https://zenodo.org/records/24553440
    uv run research/news.py groundsource.parquet Kogi Adamawa
"""

import sys

import pandas as pd
import shapely
from common import DATA, lgas

areas = lgas(sys.argv[2:])
shapes = areas["shape"].to_numpy()
reports = pd.read_parquet(sys.argv[1])
places = shapely.make_valid(shapely.from_wkb(reports.pop("geometry")))
report, area = shapely.STRtree(places).query(shapes, predicate="intersects")[::-1]
share = shapely.area(shapely.intersection(places[report], shapes[area])) / shapely.area(
    places[report]
)
report, area = report[share > 0.5], area[share > 0.5]
columns = [
    "flood_start_date",
    "flood_end_date",
    "english_location_name",
    "location_type",
    "area_km2",
]
table = reports.iloc[report][["uuid", *columns]].reset_index(drop=True)
table.insert(0, "pcode", areas.pcode.to_numpy()[area])
table = table.rename(columns={"flood_start_date": "start", "flood_end_date": "end"})
table[["start", "end"]] = table[["start", "end"]].apply(pd.to_datetime)
DATA.mkdir(exist_ok=True)
table.to_parquet(DATA / "news.parquet", index=False)
print(len(table), "reports in", table.pcode.nunique(), "LGAs")
