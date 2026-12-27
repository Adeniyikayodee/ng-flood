# /// script
# requires-python = ">=3.11"
# dependencies = ["gcsfs", "pandas", "pyarrow", "shapely>=2.0", "xarray", "zarr>=3"]
# ///
"""Build src/ng_flood/rivers.json from Google's public GRRR archive (CC BY 4.0): the gauge on the
largest river within 5 km of each LGA, and that river's 2-year flood in m3/s.

    uv run scripts/rivers.py
"""

import json
from pathlib import Path

import gcsfs
import pandas as pd
import shapely
import xarray as xr

ROOT = Path(__file__).parent.parent / "src" / "ng_flood"
ARCHIVE = "flood-forecasting/hydrologic_predictions/distributed_model_2026_11/"
NEAR = 5 / 111
"""Degrees, about 5 km."""

fs = gcsfs.GCSFileSystem(token="anon")
floods = pd.read_parquet(ARCHIVE + "return_periods.parquet", filesystem=fs)
floods.columns = floods.columns.astype(float)
store = fs.get_mapper(ARCHIVE + "subhybas_outlet_locations_UNOFFICIAL.zarr")
gauges = xr.open_zarr(store, chunks=None).load().to_dataframe()
gauges.index = gauges.index.astype(str)
gauges = gauges[gauges.latitude.between(4, 14.2) & gauges.longitude.between(2.4, 15)]
gauges = gauges.join(floods[2.0].rename("flood"), how="inner").sort_values("flood")
points = shapely.points(gauges.longitude, gauges.latitude)

data = json.loads((ROOT / "areas.json").read_text(encoding="utf-8"))
rivers = {}
for _, _, pcode, rings in data["lgas"]:
    xy = [
        [(x / data["scale"], y / data["scale"]) for x, y in zip(r[::2], r[1::2], strict=True)]
        for r in rings
    ]
    shape = shapely.union_all([shapely.make_valid(shapely.Polygon(ring)) for ring in xy])
    near = gauges[shapely.distance(shape, points) <= NEAR]
    if len(near):
        rivers[pcode] = [near.index[-1], round(near.flood.iloc[-1])]

out = {"source": "Google GRRR, model of November 2026, CC BY 4.0", "rivers": rivers}
(ROOT / "rivers.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
print(len(rivers), "of", len(data["lgas"]), "LGAs have a river")
