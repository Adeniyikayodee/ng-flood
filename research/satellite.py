# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx", "ng-flood", "numpy", "pandas", "pyarrow", "rasterio", "shapely>=2.0"]
#
# [tool.uv.sources]
# ng-flood = { path = "..", editable = true }
# ///
"""Build research/data/satellite.parquet: the flooded and the judgeable land of each LGA on every
radar pass from June to November, from Copernicus Global Flood Monitoring (Sentinel-1).

    uv run research/satellite.py Kogi Adamawa

Radar cannot judge towns, dense trees or steep land, so `clear_km2` leaves them out.
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import cache

import httpx
import numpy as np
import pandas as pd
import rasterio
import shapely
from common import DATA, lgas
from rasterio.features import rasterize
from rasterio.warp import transform_geom

os.environ |= {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "3"}
SEARCH = "https://stac.eodc.eu/api/v1/search"
MONTHS = [f"{y}-{m:02d}" for y in range(2016, 2027) for m in range(6, 12)]
STEP = 8
"""Read every 8th pixel: 160 m, which the files hold as an overview."""
NO_DATA = 255

areas = lgas(sys.argv[1:])
shapes = [shapely.geometry.mapping(shape) for shape in areas["shape"]]


def passes(month: str) -> list[dict]:
    last = pd.Period(month).days_in_month
    query = {
        "collections": ["GFM"],
        "intersects": shapely.geometry.mapping(shapely.box(*shapely.total_bounds(areas["shape"]))),
        "datetime": f"{month}-01T00:00:00Z/{month}-{last}T23:59:59Z",
        "limit": 1000,
    }
    page = httpx.post(SEARCH, json=query, timeout=90).raise_for_status().json()
    assert all(link["rel"] != "next" for link in page["links"]), f"{month} has a second page"
    return page["features"]


@cache
def zones(crs: str, transform: rasterio.Affine, size: tuple[int, int]) -> np.ndarray:
    """The LGA of each pixel, from 1; 0 for none."""
    burn = [(transform_geom("EPSG:4326", crs, s), i) for i, s in enumerate(shapes, 1)]
    return rasterize(burn, size, transform=transform, dtype="uint16")


def read(url: str) -> tuple[np.ndarray, np.ndarray]:
    with rasterio.open(url) as file:
        size = file.height // STEP, file.width // STEP
        return file.read(1, out_shape=size), zones(
            file.crs.to_wkt(), file.transform * rasterio.Affine.scale(STEP), size
        )


def tally(item: dict) -> pd.DataFrame | None:
    flood, zone = read(item["assets"]["ensemble_flood_extent"]["href"])
    seen = (flood != NO_DATA) & (zone > 0)
    if not seen.any():
        return None
    clear = seen & (read(item["assets"]["exclusion_mask"]["href"])[0] == 0)
    km2 = (item["properties"]["gsd"] * STEP / 1000) ** 2
    count = lambda mask: np.bincount(zone[mask], minlength=len(areas) + 1)[1:] * km2  # noqa: E731
    frame = pd.DataFrame(
        {
            "pcode": areas.pcode,
            "date": item["properties"]["datetime"][:10],
            "seen_km2": count(seen),
            "clear_km2": count(clear),
            "flood_km2": count(clear & (flood == 1)),
        }
    )
    return frame[frame.seen_km2 > 0]


with ThreadPoolExecutor(6) as pool:
    items = [item for month in pool.map(passes, MONTHS) for item in month]
print(len(items), "maps", flush=True)
with ThreadPoolExecutor(16) as pool:
    table = pd.concat(pool.map(tally, items))
table = table.groupby(["pcode", "date"], as_index=False).sum()
table["date"] = pd.to_datetime(table.date)
DATA.mkdir(exist_ok=True)
table.to_parquet(DATA / "satellite.parquet", index=False)
print(len(table), "LGA passes")
