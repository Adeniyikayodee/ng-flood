"""What the research scripts share."""

import json
import os
from importlib.resources import files
from pathlib import Path

import pandas as pd
import shapely

from ng_flood.assess import TESTED_M3S
from ng_flood.geometry import scaled
from ng_flood.rivers import rivers

DATA = Path(os.environ.get("NG_FLOOD_DATA", Path(__file__).parent / "data"))


def lgas(states: list[str]) -> pd.DataFrame:
    """The LGAs of these states near a river large enough to be scored."""
    large = {pcode for pcode, river in rivers().items() if river.flood_m3s >= TESTED_M3S}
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
        if state in states and pcode in large
    ]
    return pd.DataFrame(rows, columns=["state", "lga", "pcode", "shape"])
