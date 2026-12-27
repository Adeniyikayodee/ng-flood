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

Radar cannot judge towns, dense trees or steep land, so `clear_km2` leaves them out. A map
with no mask of such land judges nothing. Each month is saved, so a stopped run resumes.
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
AROUND = shapely.union_all(areas["shape"]).simplify(0.05).buffer(0.1).simplify(0.05)


def passes(month: str) -> list[dict]:
    last = pd.Period(month).days_in_month
    query = {
        "collections": ["GFM"],
        "intersects": shapely.geometry.mapping(AROUND),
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
    mask = item["assets"].get("exclusion_mask")
    clear = seen & (read(mask["href"])[0] == 0) if mask else np.zeros_like(seen)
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


PARTS = DATA / "satellite" / "-".join(sys.argv[1:])
PARTS.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(16) as pool:
    for month in MONTHS:
        if (part := PARTS / f"{month}.parquet").exists():
            continue
        items = passes(month)
        tables = [table for table in pool.map(tally, items) if table is not None]
        if tables:
            pd.concat(tables).to_parquet(part, index=False)
        bare = sum("exclusion_mask" not in item["assets"] for item in items)
        print(month, len(items), "maps,", bare, "with no mask", flush=True)
table = pd.concat(map(pd.read_parquet, sorted(PARTS.glob("*.parquet"))))
table = table.groupby(["pcode", "date"], as_index=False).sum()
table["date"] = pd.to_datetime(table.date)
table.to_parquet(DATA / "satellite.parquet", index=False)
print(len(table), "LGA passes")
