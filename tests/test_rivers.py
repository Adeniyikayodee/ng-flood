from __future__ import annotations

from ng_flood.rivers import rivers


def test_lokoja_is_on_the_niger() -> None:
    lokoja = rivers()["NG023012"]
    assert lokoja.gauge_id.startswith("subhybas_")
    assert lokoja.flood_m3s > 30_000


def test_an_lga_far_from_any_river_has_none() -> None:
    assert 700 < len(rivers()) < 774
