"""What the research scripts share."""

import json
from importlib.resources import files
from pathlib import Path

import pandas as pd
import shapely

from ng_flood.geometry import scaled

DATA = Path(__file__).parent / "data"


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
