# Testing ng-flood against real floods

ng-flood's rules are a first guess. This is how we will find out if they work.

## The question

When ng-flood said `FORECAST`, did the place flood? When it said `NONE`, did it
stay dry? How much warning did it give? And how often did it have to say
`UNKNOWN`?

## The data

**What ng-flood said.** Google's public archive of past forecasts has no
flood maps, so one download a day will be saved on the `archive` branch once
the API key is set. Any saved answer can be replayed:

```sh
ng-flood --sites lgas.csv --snapshot 2027/09/14.json.gz --at 2027-09-14T07:17:00+00:00 --by lga
```

**What Google forecast before that.** Google's public
[GRRR archive](https://developers.google.com/flood-forecasting) holds its new
model's river flows, forecast up to 10 days ahead, from 2016 to October 2026.
It has no flood maps, so it can test `WATCH` but not `FORECAST`.
`research/signals.py` reads it.

**What happened.** For each flood season:

- NEMA situation reports: which LGAs flooded, and when.
- Flood extents mapped from satellite radar (Copernicus EMS, UNOSAT).
- Impact data on [HDX](https://data.humdata.org/group/nga).

The pilot in Kogi and Adamawa uses two sources so far:
[Groundsource](https://zenodo.org/records/24553440), floods found in news reports, and
Copernicus Global Flood Monitoring, floods seen by radar. `research/labels.py` marks each
LGA and week as flooded, probable, dry or unknown. A week nobody saw is unknown, never dry.
Rules are set on 2016 to 2022. The seasons from 2023 are kept for one final test.

**What we must beat.** NIHSA's Annual Flood Outlook names the LGAs at high risk
each year. If ng-flood does no better than that list, it adds nothing.

## The test

For every archived day and every LGA:

1. Replay ng-flood's answer for that day.
2. Check if the LGA flooded in the days that followed.
3. Count the results.

| We measure | Meaning |
| --- | --- |
| Hit rate | Of the LGAs that flooded, how many got `FORECAST` or `WATCH` first. |
| False alarms | Of the `FORECAST` answers, how many saw no flood. |
| Lead time | Hours between the first warning and the flood. |
| Blind spots | How often the answer was `UNKNOWN`. |

Then we do the same for the NIHSA outlook and compare.

## The pilot's pass mark

Set before any score was seen. It covers LGAs within 5 km of a river whose 2-year flood is
at least 1,000 m³/s.

- **Warned:** the forecast issued 3 days ahead puts a gauge over its 2-year flood on any day
  of the week.
- **Which gauges:** any gauge linked to the LGA, only its main river, or any linked gauge on
  a river of at least 100, 300 or 1,000 m³/s.
- **Flood weeks:** flooded or probable. **False alarms:** the share of warned weeks that were
  dry, leaving out unknown weeks.
- **Rival:** a calendar that warns in as many LGA-weeks, in the weeks of the year that flooded
  most in other seasons.

The rule that beats the calendar by most on 2016 to 2022 is tested once on 2023 onwards. It
passes if it catches at least 10 points more flood weeks than the calendar, with a lower false
alarm share. If not, the feature does not ship.

On 2016 to 2022 the main river rule won: it caught 72% of flood weeks against the calendar's
40%, with 30% false alarms against 55%. It is the rule to test.

### Result, 2023 to October 2026

| | Main river rule | Calendar |
| --- | --- | --- |
| Flood weeks caught, of 184 | 29% | 9% |
| False alarms, where the outcome is known | 30% | 73% |

It passes. But it misses 7 flood weeks in 10, and most of its lead comes from 2024. In 2025 it
caught 6 of 71 and the calendar 13. A warning is worth acting on. No warning says little.

This test is spent: any new rule needs seasons after October 2026.

## The other Niger and Benue states

Set before any score was seen. The same rule, labels and calendar, with nothing tuned again, in
the 82 LGAs near a river of at least 1,000 m³/s in Anambra, Bayelsa, Benue, Delta, Edo, Kebbi,
Kwara, Nasarawa, Niger, Rivers and Taraba. Imo has no such LGA.

On 2023 to October 2026, all states together, the rule must:

1. catch at least 10 points more flood weeks than the calendar;
2. have a lower false alarm share;
3. still catch more than the calendar when any one season is left out.

If it passes, a state may quote the record only if at least 10 of its own warnings could be
checked, and it beats the calendar there on both counts. If it fails, `WATCH` stays marked as
untested outside Kogi and Adamawa, and the failure is reported.

### Result, 2023 to October 2026

| | Main river rule | Calendar |
| --- | --- | --- |
| Flood weeks caught, of 569 | 26% | 15% |
| False alarms, where the outcome is known | 60% | 72% |
| Lead with its best season left out | 9.7 points | |

It passes, narrowly. The lead is 11 points, but resampling the LGAs puts it anywhere from 5 to
17 (90% range). Of 375 warnings that could be checked, 149 came true: 4 in 10, against 7 in 10 in
the pilot. It misses 3 flood weeks in 4.

- **May quote the record:** Anambra, Bayelsa, Benue, Delta, Kwara, Nasarawa, Niger and Taraba.
- **May not:** Kebbi, where the calendar did better, and Edo and Rivers, with under 10 checked
  warnings.

The labels are weaker here than in the pilot. On 2016 to 2022, radar showed a flood on 51% of
passes near a news report and 9% of quiet ones, against 68% and 5%. Some LGAs are counted twice
on one day; dropping every dry week that could rest on this leaves the lead at 11 points and false
alarms at 60%.

These seasons are now spent here too.

## The rules to tune

Each rule changes the answers. We replay the archive with each one changed and
keep what works best.

- **Staleness:** is 48 hours right?
- **Range:** is 150 km too far, or not far enough?
- **Basins:** should the next basin downstream count? Is level 8 the right size?
- **Unverified gauges:** are they good enough to give `NONE`?
- **Alert areas:** should being inside one be `WATCH` or `FORECAST`?

## Floods to study first

- The 2022 floods along the Niger and Benue, the largest in a decade.
- The Mokwa flash flood of May 2025, a test of the flash flood forecast.
- The Maiduguri flood of September 2024, after the Alau dam failed. ng-flood
  cannot forecast a dam failure. This case shows what `NONE` misses.

## What would change the design

- Many floods with no warning: the forecast does not reach far enough, or the
  basin rule is too strict.
- Many false alarms: alert areas or unverified gauges count for too much.
- `UNKNOWN` almost everywhere: the rules are too strict to be useful.

Results will be published here, with the code to reproduce them.
