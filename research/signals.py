# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "gcsfs", "ng-flood", "numpy", "pandas", "pyarrow", "shapely>=2.0", "xarray", "zarr>=3",
# ]
#
# [tool.uv.sources]
# ng-flood = { path = "..", editable = true }
# ///
"""Build research/data/signals.parquet: how high Google's past forecasts put the rivers of each
LGA, by issue day and lead time, from the public GRRR reforecast (2016 to October 2026).

    uv run research/signals.py Kogi Adamawa

The reforecast holds flows, not flood maps, so this can grade WATCH but never FORECAST.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files
from pathlib import Path

import gcsfs
import numpy as np
import pandas as pd
import shapely
import xarray as xr

from ng_flood.assess import RANGE_KM
from ng_flood.basins import bundled
from ng_flood.geometry import scaled

ROOT = "flood-forecasting/hydrologic_predictions/distributed_model_2026_11/"
DATA = Path(__file__).parent / "data"
LEADS = range(1, 8)
YEARS = (2.0, 5.0, 20.0)
"""Return periods, in years, that a flow is compared with."""
KM = 1 / 111
CHUNK = 128
"""Gauges in one chunk of the archive."""


def lgas(states: list[str]) -> pd.DataFrame:
    data = json.loads(files("ng_flood").joinpath("areas.json").read_text(encoding="utf-8"))
    rows = [
        (
            state,
            name,
            pcode,
            shapely.union_all(
                [shapely.make_valid(shapely.Polygon(scaled(r, data["scale"]))) for r in rings]
            ),
        )
        for state, name, pcode, rings in data["lgas"]
        if state in states
    ]
    return pd.DataFrame(rows, columns=["state", "lga", "pcode", "shape"])


def link(areas: pd.DataFrame, gauges: pd.DataFrame) -> dict[str, tuple[str | None, list[str]]]:
    """For each LGA: the largest river within 5 km, if any, and every gauge that ng-flood's basin
    rule lets speak for a site on a 5 km grid over it."""
    basins = bundled()
    points = shapely.points(gauges.longitude, gauges.latitude)
    homes = np.array(
        [basins.at(a, b) or 0 for a, b in zip(gauges.latitude, gauges.longitude, strict=True)]
    )
    linked = {}
    for area in areas.itertuples():
        west, south, east, north = area.shape.bounds
        grid = shapely.points(
            *np.meshgrid(np.arange(west, east, 0.05), np.arange(south, north, 0.05))
        )
        sites = [*grid[shapely.contains(area.shape, grid)], area.shape.representative_point()]
        reach = frozenset().union(*(basins.reach(basins.at(p.y, p.x)) for p in sites))
        away = shapely.distance(area.shape, points)
        cover = np.isin(homes, list(reach)) & (away <= RANGE_KM * KM)
        near = gauges.loc[away <= 5 * KM, 2.0]
        main = near.idxmax() if len(near) else None
        linked[area.pcode] = main, list(gauges.index[cover])
    return linked


def flows(archive: xr.DataArray, wanted: pd.Series) -> np.ndarray:
    """Forecast flows as (gauge, issue day, lead), one read for each chunk."""
    out = np.empty((len(wanted), archive.sizes["issue_time"], len(LEADS)), "f4")
    chunks = wanted.to_numpy() // CHUNK

    def read(chunk: int) -> None:
        rows = np.flatnonzero(chunks == chunk)
        block = archive[chunk * CHUNK : (chunk + 1) * CHUNK].to_numpy()
        out[rows] = block[wanted.to_numpy()[rows] - chunk * CHUNK][:, :, list(LEADS)]

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(read, np.unique(chunks)))
    return out


def main(states: list[str]) -> None:
    fs = gcsfs.GCSFileSystem(token="anon")
    limits = pd.read_parquet(ROOT + "return_periods.parquet", filesystem=fs)
    limits.columns = limits.columns.astype(float)
    outlets = xr.open_zarr(
        fs.get_mapper(ROOT + "subhybas_outlet_locations_UNOFFICIAL.zarr"), chunks=None
    )
    gauges = outlets.load().to_dataframe()
    gauges.index = gauges.index.astype(str)
    areas = lgas(states)
    west, south, east, north = shapely.total_bounds(areas["shape"].to_numpy())
    pad = (RANGE_KM + 10) * KM
    gauges = gauges[
        gauges.latitude.between(south - pad, north + pad)
        & gauges.longitude.between(west - pad, east + pad)
    ].join(limits[list(YEARS)], how="inner")
    linked = link(areas, gauges)

    archive = xr.open_zarr(
        fs.get_mapper(ROOT + "reforecast/streamflow.zarr"), chunks=None
    ).streamflow
    ids = pd.Series(np.arange(archive.sizes["gauge_id"]), archive.gauge_id.to_numpy().astype(str))
    wanted = ids[ids.index.isin({g for main, cover in linked.values() for g in (main, *cover)})]
    print(len(wanted), "gauges in", len(np.unique(wanted // CHUNK)), "chunks", flush=True)
    flow = flows(archive, wanted)
    row = pd.Series(np.arange(len(wanted)), wanted.index)
    over = np.stack([flow > gauges.loc[wanted.index, y].to_numpy()[:, None, None] for y in YEARS])

    days = archive.issue_time.to_numpy()
    frames = []
    for area in areas.itertuples():
        main, cover = linked[area.pcode]
        seen = over[:, row[cover].to_numpy()].sum(axis=1)
        frame = pd.DataFrame(
            {
                "pcode": area.pcode,
                "issued": np.repeat(days, len(LEADS)),
                "lead": np.tile(LEADS, len(days)),
                "main_gauge": main,
                "main_flow": np.nan,
                "main_years": np.nan,
                "gauges": len(cover),
            }
        )
        if main:
            high = [over[i, row[main]].ravel() for i in (2, 1, 0)]
            frame["main_flow"] = flow[row[main]].ravel()
            frame["main_years"] = np.select(high, YEARS[::-1], 0.0)
        for i, years in enumerate(YEARS):
            frame[f"over_{years:g}"] = seen[i].ravel()
        frames.append(frame)
    DATA.mkdir(exist_ok=True)
    table = areas.drop(columns="shape").merge(pd.concat(frames), on="pcode")
    table.to_parquet(DATA / "signals.parquet", index=False)
    print(len(table), "rows;", int(table.main_flow.isna().sum()), "with no flow")


main(sys.argv[1:] or ["Kogi", "Adamawa"])
