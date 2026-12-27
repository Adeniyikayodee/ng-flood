"""The largest river near each LGA. Pure: reads only its bundled data."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files


@dataclass(frozen=True, slots=True)
class River:
    gauge_id: str
    """Google's gauge on the largest river within 5 km of the LGA."""
    flood_m3s: float
    """The river's 2-year flood."""


@cache
def rivers() -> dict[str, River]:
    """The main river of each LGA, by P-code. An LGA with none near is left out."""
    data = json.loads(files("ng_flood").joinpath("rivers.json").read_text(encoding="utf-8"))
    return {pcode: River(gauge, flood) for pcode, (gauge, flood) in data["rivers"].items()}
