# ng-flood

[![PyPI](https://img.shields.io/pypi/v/ng-flood)](https://pypi.org/project/ng-flood/)
[![CI](https://github.com/Adeniyikayodee/ng-flood/actions/workflows/ci.yml/badge.svg)](https://github.com/Adeniyikayodee/ng-flood/actions/workflows/ci.yml)

**Check Google's flood forecast for any place in Nigeria.**

Google forecasts river floods in Nigeria days ahead. But those forecasts are
drawn around river stations and map shapes, not around homes, wards and LGAs.
ng-flood joins the two. Give it one place, or a list of thousands. It tells you
if a flood is forecast there, how soon, and how often such warnings came true.

> **This is research software, not an official warning.** Follow
> [NEMA](https://nema.gov.ng) and [NIHSA](https://nihsa.gov.ng). No warning from
> ng-flood does not mean a place is safe.

![ng-flood run in a terminal on sample data: one place in Makurdi gets WATCH with its track record, four households get one of each answer, and 240 households in Kogi become one line for each LGA](https://raw.githubusercontent.com/Adeniyikayodee/ng-flood/main/docs/demo.gif)

## Get started

You need two things:

- [uv](https://docs.astral.sh/uv/), which runs ng-flood without installing it.
- A Google Flood Forecasting API key. Google gives access through a
  [waitlist](https://developers.google.com/flood-forecasting), so ask early.

Check one place, latitude first:

```sh
export GOOGLE_FLOOD_API_KEY=...
uvx ng-flood 7.8023 6.7333
```

```
Verdict:  FORECAST
Point:    lat 7.8023, lng 6.7333
LGA:      Lokoja, Kogi
Area:     postcode not resolved
Riverine: inside HIGH area of gauge ..., SEVERE, trend RISE
Lead:     48 h until the forecast window opens
...
```

If the LGA line names the wrong place, the numbers are probably swapped. For
machine output, add `--json`.

## Read the answer

Every place gets one of four answers.

| Answer | What it means | What it doesn't mean |
| --- | --- | --- |
| `FORECAST` | A flood map, or Google's flash flood forecast, covers this place. | That the flood is certain. |
| `WATCH` | The main river near this LGA is forecast to run high, but no flood map covers this place. | That water will reach this place. |
| `NONE` | The gauges on this river are calm, and no flood map covers this place. | That this place is safe. |
| `UNKNOWN` | There is not enough fresh, trusted data to say. | That nothing is wrong. |

When ng-flood is not sure, it says `UNKNOWN`. It never guesses `NONE`. Rain
flooding in towns, the sea and dam failures are not part of the forecast.

### How far to trust it

We tested `WATCH` on past forecasts for 101 riverside LGAs in 13 states, against
news reports and satellite radar. The rival is a simple calendar that warns just
as often, in the weeks that usually flood.

![Bar chart. Flood weeks caught: 29% against 9% for a calendar in Kogi and Adamawa, 26% against 15% in 11 more states. Warnings that came true: 70% against 27%, and 40% against 28%](https://raw.githubusercontent.com/Adeniyikayodee/ng-flood/main/docs/results.png)

- **Act on a warning with care.** How often it came true depends on the state.
- **Don't rely on silence.** River warnings missed more than 7 in 10 flood weeks.

| States | Warnings that came true, where we could check |
| --- | --- |
| Kogi, Adamawa | 53 of 76 |
| Anambra, Bayelsa, Benue, Delta, Kwara, Nasarawa, Niger, Taraba | 124 of 315 |
| Kebbi | 20 of 51, no better than a calendar |
| Edo, Rivers | Too few to say |
| All others | Not tested |

`FORECAST` has not been tested, because Google's archive of past forecasts has
no flood maps. Each `WATCH` and `NONE` carries its result in `track_record`. For
the method and its weak points, see [how we test ng-flood](https://github.com/Adeniyikayodee/ng-flood/blob/main/docs/validation.md).

## Check many places

Put them in a CSV with `id`, `lat` and `lng` columns. The forecasts download
once, and each row becomes one line of JSON.

```sh
uvx ng-flood --sites households.csv >> results.jsonl
```

```json
{"id": "hh-0142", "state": "Kogi", "lga": "Lokoja", "verdict": "FORECAST", "lead_hours": 48.0, "...": "..."}
```

### Roll up by area

To plan by LGA, add `--by lga`. You get one line per LGA, worst first.

```sh
uvx ng-flood --sites households.csv --by lga
```

```json
{"area": "NG023012", "state": "Kogi", "lga": "Lokoja", "sites": 12, "verdict": "FORECAST",
 "FORECAST": 3, "WATCH": 0, "UNKNOWN": 1, "NONE": 8, "errors": 0, "lead_hours": 36.0}
```

An area gets the worst answer among its places. `UNKNOWN` counts as worse than
`NONE`, so one blind spot stops an area looking clear. Every place is counted
somewhere, so the rows always add up to your CSV.

| Flag | Rolls up by |
| --- | --- |
| `--by lga` | LGA, keyed by OCHA's P-code |
| `--by state` | State |
| `--areas wards.geojson --by wardname` | Any shapes you bring, such as GRID3 wards |
| `--by postcode` | NIPOST postcode area (sends each place to NIPOST) |

Add `--records FILE` to keep the line for each place as well.

### Data from KoBoToolbox or ODK

Name the columns your export uses. Give a GPS accuracy column, and any place
with a fix worse than 100 m gets a note.

```sh
uvx ng-flood --sites export.csv --id-col _uuid \
  --lat-col _gps_latitude --lng-col _gps_longitude --accuracy-col _gps_precision
```

`--keep ward,village` copies other columns into each line. Each `id` must be
unique. A row that cannot be read gets an `error`, and the rest carry on.

## Work offline

Download the forecasts once, then check places with no internet and no key.

```sh
uvx ng-flood --fetch today.json.gz
uvx ng-flood --sites households.csv --snapshot today.json.gz
```

Freshness is judged at the time you run it. Flash floods are forecast a day
ahead, so a calm download more than 24 hours old gives `UNKNOWN`, not `NONE`.

## Check a past answer

Every line records the station, the forecast, when Google issued it, when it
was checked, and the rules that judged it. An answer from a download also
carries `snapshot`, a fingerprint of that file. To replay it exactly:

```sh
uvx ng-flood 7.8023 6.7333 --snapshot today.json.gz --at 2026-10-04T12:00:00+00:00
```

`--evidence kml/` also saves every flood map that covered a place.

Google's public archive of past forecasts has no flood maps. So once the
`GOOGLE_FLOOD_API_KEY` secret is set, this repository saves one download a day
on an `archive` branch, to check answers against the floods that follow. No
days are saved yet.

## How an answer is made

![Animated map of a main river, a smaller river, their gauges and your place, showing what leads to each of the four answers](https://raw.githubusercontent.com/Adeniyikayodee/ng-flood/main/docs/flow.gif)

Google measures rivers at **gauges**: real stations, and model points along
the river. When a gauge forecasts a flood, it can publish a **flood map**, a
shape showing where the water may reach.

A gauge only speaks for a place on its own river. ng-flood uses **river
basins**, the patch of land that drains into each stretch of river. A gauge
counts for a place when it sits:

- in the same basin,
- in any basin upstream, or
- in the next basin downstream,

and within 150 km. A calm gauge over a hill, on another river, counts for
nothing. Gauges in Benin, Niger and Cameroon count too, because their rivers
flow into Nigeria.

Then:

- Inside a flood map: `FORECAST`.
- Inside the wider area where Google sends phone alerts, but not a map:
  `WATCH`.
- A raised gauge on the LGA's main river, when no map covers the place:
  `WATCH`. If that gauge is not in the feed, any raised gauge on the river
  counts.
- A raised gauge only on a smaller or more distant river: `UNKNOWN`.
- A fresh, verified gauge on the river, no raised gauge, and every map read:
  `NONE`.
- Anything else: `UNKNOWN`.

A river forecast older than 48 hours is stale. Google marks some gauges as not
yet checked against real measurements. Those can raise an alarm, but never give
`NONE`. The 150 km, 48 hour and basin rules are a first guess that we have not
tuned.

## From code or an AI assistant

From Python:

```python
import os

from ng_flood import Client, Failure

with Client(os.environ["GOOGLE_FLOOD_API_KEY"]) as client:
    result = client.assess(7.8023, 6.7333)
if not isinstance(result, Failure):
    print(result.verdict, result.lga, result.track_record)
```

As an MCP server, with one tool, `check_flood_forecast`:

```json
{
  "mcpServers": {
    "ng-flood": {
      "command": "uvx",
      "args": ["--from", "ng-flood[mcp]", "ng-flood-mcp"],
      "env": { "GOOGLE_FLOOD_API_KEY": "..." }
    }
  }
}
```

## Privacy

Forecasts are downloaded whole and checked on your machine. Your places never
leave it, unless you ask for postcodes with `--postcode` or `--by postcode`, or
give a NIPOST key to the library or MCP server. Keep names out of the `id`
column.

## Limits

- It checks coordinates, not typed addresses or postcodes.
- LGA lines are simplified to about 500 m, so a place on a border may land in
  the next LGA. Flash flood cells are about 20 km wide.
- A coordinate must be inside Nigeria's border, drawn about 10 km outside the
  real line so places on the edge still count.
- A busy or failed request is tried three times. After three failures in a row,
  ng-flood stops asking that service for the rest of the run.
- If Google cannot be reached, every place still gets a line with the error and
  the time. The exit code is 1 when no place could be checked.
- ng-flood follows Google's published format but has not been run against the
  live API yet.

## Keys

- **Google:** join the
  [waitlist](https://developers.google.com/flood-forecasting), enable the Flood Forecasting API on your Cloud
  project, and create an API key.
- **NIPOST**, only for postcodes: a free level 1 key from the
  [developer dashboard](https://dashboard.postcode.gov.ng). Set it as
  `NG_POSTCODE_API_KEY`.

## Develop

```sh
uv run --group dev ruff check . && uv run --group dev mypy && uv run --group dev pytest
```

`scripts/basins.py`, `scripts/areas.py` and `scripts/rivers.py` rebuild the
bundled basins, LGAs and main rivers.
`uv run --with pillow scripts/record.py` redraws the images in `docs/`.

## Research

ng-flood is a research project by the
[Geohazards Risk Mapping Initiative](https://www.georiskmap.org/about) (GRMI),
which makes and shares flood risk maps for communities in Nigeria. It asks one question: can a global flood
forecast become a warning a local responder can act on, place by place?

Findings, field data and
[issues](https://github.com/Adeniyikayodee/ng-flood/issues) are welcome.

## Credits

- Flood forecasts: Google Flood Forecasting, CC BY 4.0.
- River basins: HydroBASINS v1c, HydroSHEDS License. Lehner and Grill (2013),
  Hydrological Processes 27(15).
- Past river forecasts: Google Runoff Reanalysis and Reforecast.
- States and LGAs: OCHA COD-AB Nigeria, CC BY-IGO.
- Postcodes: NIPOST.

ng-flood is not linked to any of them.

MIT licensed.
