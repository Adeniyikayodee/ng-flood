"""Render docs/demo.gif, docs/flow.gif and docs/results.png. The demo runs the
real ng-flood on a sample snapshot, so no key is needed and every line on screen is its own output.

    uv run --with pillow scripts/record.py
"""

from __future__ import annotations

import gzip
import json
import random
import re
import subprocess
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from textwrap import wrap

from PIL import Image, ImageDraw, ImageFont

from ng_flood.areas import lgas
from ng_flood.rivers import rivers

DOCS = Path(__file__).parent.parent / "docs"
MONO = (
    "/System/Applications/Utilities/Terminal.app/Contents/Resources/Fonts/SF-Mono-Regular.otf",
    "/System/Library/Fonts/Menlo.ttc",
    "DejaVuSansMono.ttf",
)
SANS = ("/System/Library/Fonts/HelveticaNeue.ttc", "DejaVuSans.ttf")
W, H = 800, 440
DRAWN, SAVED = 4, 2
"""Pixels for each unit: drawn large, then shrunk for smooth edges."""
BG, PANEL, EDGE = "#0b0f14", "#111720", "#1e2733"
TEXT, SOFT, DIM = "#e8edf2", "#93a0ae", "#56616e"
WATER, CALM = "#24557a", "#5fb0e5"
VERDICT = {"FORECAST": "#ff6b5e", "WATCH": "#f2b134", "NONE": "#4cc38a", "UNKNOWN": "#93a0ae"}

Point = tuple[float, float]


@cache
def font(paths: tuple[str, ...], size: float, index: int = 0) -> ImageFont.FreeTypeFont:
    for path in paths:
        try:
            return ImageFont.truetype(path, int(size * DRAWN), index if path in SANS[:1] else 0)
        except OSError:
            continue
    raise SystemExit("no font found")


def mix(a: str, b: str, t: float) -> str:
    pairs = ((int(a[i : i + 2], 16), int(b[i : i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in pairs)


class Canvas:
    """A frame, drawn in units of an 800 by 440 screen."""

    def __init__(self) -> None:
        self.image = Image.new("RGB", (W * DRAWN, H * DRAWN), BG)
        self.draw = ImageDraw.Draw(self.image)

    def text(
        self, x: float, y: float, text: str, face: ImageFont.FreeTypeFont, fill: str, at: str = "lm"
    ) -> float:
        """Draw the text and return where it ends."""
        self.draw.text((x * DRAWN, y * DRAWN), text, font=face, fill=fill, anchor=at)
        return x + face.getlength(text) / DRAWN

    def box(self, x0: float, y0: float, x1: float, y1: float, r: float, fill: str) -> None:
        area = tuple(v * DRAWN for v in (x0, y0, x1, y1))
        self.draw.rounded_rectangle(area, r * DRAWN, fill)

    def dot(self, at: Point, r: float, fill: str | None, line: str | None = None) -> None:
        x, y = at
        area = tuple(v * DRAWN for v in (x - r, y - r, x + r, y + r))
        self.draw.ellipse(area, fill, line, 2 * DRAWN if line else 0)

    def stroke(self, points: Sequence[Point], width: float, fill: str) -> None:
        for point in points:
            self.dot(point, width / 2, fill)

    def done(self) -> Image.Image:
        return self.image.resize((W * SAVED, H * SAVED), Image.Resampling.LANCZOS)


def shades() -> list[int]:
    """One palette for every frame, so no colour shifts: each ink faded into each surface."""
    inks = [TEXT, SOFT, DIM, CALM, WATER, EDGE, *VERDICT.values()]
    flood = mix(PANEL, VERDICT["FORECAST"], 0.28)
    fades = [mix(s, i, t / 9) for s in (PANEL, BG) for i in inks[:-1] for t in range(1, 10)]
    colours = [BG, PANEL, flood, *fades, *(mix(flood, i, t / 6) for i in inks for t in range(1, 7))]
    return [int(c[i : i + 2], 16) for c in dict.fromkeys(colours) for i in (1, 3, 5)][:768]


Frames = list[tuple[Image.Image, int]]


def save(frames: Frames, path: Path) -> None:
    images = [image for image, _ in frames]
    palette = Image.new("P", (1, 1))
    palette.putpalette(shades())
    first, *rest = [image.quantize(palette=palette, dither=Image.Dither.NONE) for image in images]
    first.save(path, save_all=True, append_images=rest, duration=[ms for _, ms in frames], loop=0)
    print(path, len(frames), "frames", path.stat().st_size // 1024, "KB")


# Sample data -------------------------------------------------------------------------


def snapshot(now: datetime) -> dict[str, object]:
    issued = (now - timedelta(hours=6)).isoformat()
    window = {
        "start": (now + timedelta(hours=48)).isoformat(),
        "end": (now + timedelta(hours=96)).isoformat(),
    }

    def gauge(gid: str, lat: float, lng: float, severity: str, **more: object) -> dict[str, object]:
        return {
            "gaugeId": gid,
            "gaugeLocation": {"latitude": lat, "longitude": lng},
            "issuedTime": issued,
            "severity": severity,
            "qualityVerified": True,
            "source": "HYBAS",
        } | more

    lokoja = gauge(
        rivers()["NG023012"].gauge_id,
        7.83,
        6.75,
        "SEVERE",
        forecastTrend="RISE",
        forecastTimeRange=window,
        forecastChange={"valueChange": {"lowerBound": 0.4, "upperBound": 0.9}},
        inundationMapSet={
            "inundationMapType": "PROBABILITY",
            "inundationMaps": [{"level": "HIGH", "serializedPolygonId": "lokoja-high"}],
        },
    )
    benue = gauge(rivers()["NG007013"].gauge_id, 7.75, 8.70, "SEVERE", forecastTrend="RISE")
    kano = gauge("subhybas_sample", 12.05, 8.50, "NO_FLOODING", forecastTrend="NO_CHANGE")
    band = "6.66,7.55 6.84,7.55 6.86,7.95 6.80,8.15 6.68,8.15 6.64,7.90 6.66,7.55"
    kml = (
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Polygon><outerBoundaryIs>'
        f"<LinearRing><coordinates>{band}</coordinates></LinearRing>"
        "</outerBoundaryIs></Polygon></Document></kml>"
    )
    return {
        "format": 1,
        "fetched": now.isoformat(),
        "statuses": {
            "NG": [{"floodStatuses": [lokoja, benue, kano]}],
            "BJ": [{}],
            "NE": [{}],
            "CM": [{}],
        },
        "flashes": [{}],
        "kml": {"lokoja-high": kml},
        "complete": True,
    }


def households() -> str:
    rows = [
        ("hh-0142", 7.8023, 6.7333),
        ("hh-0143", 9.0765, 7.3986),
        ("hh-0144", 12.0022, 8.5919),
        ("hh-0145", 7.7322, 8.5391),
    ]
    return "id,lat,lng\n" + "".join(f"{i},{lat},{lng}\n" for i, lat, lng in rows)


def kogi() -> str:
    """240 households in three LGAs, scattered inside each LGA's own boundary."""
    rng, rows = random.Random(7), []
    boxes = {
        "Lokoja": (7.55, 8.10, 6.62, 6.86, 96),
        "Ajaokuta": (7.40, 7.75, 6.55, 6.80, 57),
        "Dekina": (7.35, 7.90, 7.00, 7.35, 87),
    }
    for name, (s, n, w, e, count) in boxes.items():
        while sum(r[0].startswith(name[:3].lower()) for r in rows) < count:
            lat, lng = rng.uniform(s, n), rng.uniform(w, e)
            if (lga := lgas().at(lat, lng)) and lga.name == name:
                rows.append((f"{name[:3].lower()}-{len(rows):03d}", round(lat, 4), round(lng, 4)))
    return "id,lat,lng\n" + "".join(f"{i},{lat},{lng}\n" for i, lat, lng in rows)


def run(command: str, cwd: Path) -> list[str]:
    out = subprocess.run(command, shell=True, cwd=cwd, capture_output=True, text=True, check=True)
    return out.stdout.rstrip("\n").splitlines()


# Terminal demo -----------------------------------------------------------------------

SCENES = [
    ("Check one place", ["ng-flood 7.7322 8.5391 --snapshot today.gz"]),
    (
        "Check a list",
        [
            "cat households.csv",
            "ng-flood --sites households.csv --snapshot today.gz | jq -c '{id,lga,verdict}'",
        ],
    ),
    (
        "Roll up by LGA",
        [
            "head -5 kogi.csv",
            "ng-flood --sites kogi.csv --snapshot today.gz --by lga"
            " | jq -c '{lga,sites,verdict,FORECAST}'",
        ],
    ),
]
COLUMNS = 98


def terminal(lines: list[str], scene: int, cursor: bool) -> Image.Image:
    c, mono = Canvas(), font(MONO, 12)
    c.box(16, 16, W - 16, H - 52, 10, PANEL)
    for i in range(3):
        c.dot((36 + i * 16, 36), 4.5, EDGE)
    y = 68.0
    for line in lines:
        x = 34.0
        if line.startswith("$ "):
            x, line = c.text(x, y, "$ ", mono, CALM), line[2:]
            x = c.text(x, y, line, mono, TEXT)
        else:
            for part in re.split(r"\b(FORECAST|WATCH|NONE|UNKNOWN)\b|(^[A-Z][A-Za-z]+: +)", line):
                if part:
                    x = c.text(
                        x,
                        y,
                        part,
                        mono,
                        VERDICT.get(part, SOFT if re.match(r"[A-Z]\w+: ", part) else TEXT),
                    )
        y += 21
    if cursor:
        c.box(x + 1, y - 28, x + 8, y - 14, 1, SOFT)
    x = 34.0
    for i, (title, _) in enumerate(SCENES):
        on = i == scene
        c.dot((x, H - 27), 3, CALM if on else EDGE)
        x = c.text(x + 10, H - 27, title, font(SANS, 12, 1 if on else 0), TEXT if on else DIM) + 24
    c.text(W - 34, H - 27, "Sample data", font(SANS, 11), DIM, "rm")
    return c.done()


def demo(cwd: Path) -> None:
    frames: Frames = []
    for scene, (_, commands) in enumerate(SCENES):
        shown: list[str] = []
        for command in commands:
            for n in range(0, len(command), 3):
                frames.append((terminal([*shown, f"$ {command[:n]}"], scene, True), 40))
            shown.append(f"$ {command}")
            frames.append((terminal(shown, scene, True), 350))
            for line in run(command, cwd):
                shown += wrap(line, COLUMNS, subsequent_indent=" " * 10) or [""]
                frames.append((terminal(shown, scene, False), 50))
            frames[-1] = frames[-1][0], 1200
            shown.append("")
        frames[-1] = frames[-1][0], 4200
    save(frames, DOCS / "demo.gif")


# How an answer is made ---------------------------------------------------------------

ANSWERS = {
    "FORECAST": "A flood map covers your place.",
    "WATCH": "The main river is forecast to run high, but no flood map covers your place.",
    "NONE": "The river is calm and no flood map covers your place. This is not an all-clear.",
    "UNKNOWN": "Only a smaller river is high, or data is old or missing. ng-flood will not guess.",
}
STATES = {"FORECAST": (1, 1, 0), "WATCH": (0, 1, 0), "NONE": (0, 0, 0), "UNKNOWN": (0, 0, 1)}
"""How far the flood map, the main river's gauge and the smaller river's gauge are raised."""


def curve(a: Point, b: Point, c: Point, d: Point) -> list[Point]:
    steps = [i / 400 for i in range(401)]
    x, y = (
        [
            (1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t**2 * r + t**3 * s
            for t in steps
        ]
        for p, q, r, s in zip(a, b, c, d, strict=True)
    )
    return list(zip(x, y, strict=True))


MAIN = curve((16, 120), (200, 90), (230, 330), (484, 330))
SIDE = curve((390, 18), (380, 130), (330, 190), MAIN[250])
PLACE = (222.0, 286.0)


def answer(verdict: str, state: Sequence[float], fade: float, pulse: float) -> Image.Image:
    flood, main, side = state
    c, small = Canvas(), font(SANS, 12)
    c.box(16, 16, 484, H - 16, 10, PANEL)
    if flood > 0.02:
        middle = MAIN[90:340]
        for i, point in enumerate(middle):
            edge = min(i, len(middle) - i) / 60
            c.dot(point, 84 * flood * min(1, edge) ** 0.5, mix(PANEL, VERDICT["FORECAST"], 0.28))
    c.stroke(SIDE, 5, WATER)
    c.stroke(MAIN, 13, WATER)
    for x in (0, 484):
        c.box(x, 0, x + 16, H, 0, BG)
    alarm = mix(VERDICT["WATCH"], VERDICT["FORECAST"], flood)
    for at, level, r in ((MAIN[120], main, 7), (SIDE[130], side, 5)):
        colour = mix(CALM, alarm, level)
        if level > 0.9 and pulse:
            c.dot(at, r + 16 * pulse, None, mix(alarm, PANEL, pulse))
        c.dot(at, r + 3, PANEL)
        c.dot(at, r, colour)
    c.dot(PLACE, 8, TEXT)
    c.dot(PLACE, 3.5, PANEL)
    c.text(MAIN[120][0] + 18, MAIN[120][1] - 12, "Main river gauge", small, SOFT)
    c.text(SIDE[130][0] - 16, SIDE[130][1], "Smaller river gauge", small, SOFT, "rm")
    c.text(PLACE[0] - 16, PLACE[1], "Your place", font(SANS, 12, 1), TEXT, "rm")
    y = 60.0
    for name, meaning in ANSWERS.items():
        on = fade if name == verdict else 0.0
        c.box(512, y - 9, 515, y + 9 + 58 * on, 1.5, mix(EDGE, VERDICT[name], on))
        c.text(530, y, name, font(SANS, 15, 1), mix(DIM, VERDICT[name], on))
        if on:
            for i, line in enumerate(wrap(meaning, 36)):
                c.text(530, y + 24 + i * 18, line, font(SANS, 12.5), mix(BG, TEXT, on))
        y += 44 + 58 * on
    return c.done()


def flow() -> None:
    frames: Frames = []
    names = list(ANSWERS)
    for i, name in enumerate(names):
        before, after = STATES[names[i - 1]], STATES[name]
        for step in range(1, 13):
            t = step / 12
            t = t * t * (3 - 2 * t)
            state = [a + (b - a) * t for a, b in zip(before, after, strict=True)]
            frames.append((answer(name, state, t, 0), 40))
        if any(after):
            for beat in range(24):
                frames.append((answer(name, after, 1, (beat % 12 + 1) / 13), 80))
        frames.append((answer(name, after, 1, 0), 1300 if any(after) else 3200))
    save(frames, DOCS / "flow.gif")


# Test results ------------------------------------------------------------------------

RESULTS = {
    "Flood weeks caught": {"Kogi, Adamawa": (29, 9), "11 more states": (26, 15)},
    "Warnings that came true": {"Kogi, Adamawa": (70, 27), "11 more states": (40, 28)},
}
"""Percent for WATCH and for the calendar, from docs/validation.md."""


def results() -> None:
    c, label = Canvas(), font(SANS, 13)
    c.box(16, 16, W - 16, H - 16, 10, PANEL)
    c.text(40, 50, "WATCH beats a calendar, but misses most floods", font(SANS, 18, 1), TEXT)
    x = 40.0
    for name, colour in (("ng-flood WATCH", CALM), ("Calendar warning just as often", DIM)):
        c.box(x, 77, x + 10, 87, 2, colour)
        x = c.text(x + 17, 82, name, label, SOFT) + 24
    for panel, (title, rows) in enumerate(RESULTS.items()):
        left = 40 + panel * 370
        c.text(left, 128, title, font(SANS, 14, 1), TEXT)
        for row, (place, values) in enumerate(rows.items()):
            y = 164 + row * 104
            c.text(left, y, place, label, SOFT)
            for bar, (value, colour) in enumerate(zip(values, (CALM, DIM), strict=True)):
                top = y + 16 + bar * 24
                c.box(left, top, left + 3.0 * value, top + 18, 4, colour)
                c.box(left, top, left + 5, top + 18, 0, colour)
                c.text(left + 3.0 * value + 8, top + 9.5, f"{value}%", label, TEXT)
    note = "101 riverside LGAs, 2023 to October 2026, forecast 3 days ahead."
    c.text(40, H - 58, note, font(SANS, 12), SOFT)
    c.text(40, H - 40, "Right: only warnings whose outcome is known.", font(SANS, 12), SOFT)
    c.done().save(DOCS / "results.png", optimize=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        (cwd / "today.gz").write_bytes(
            gzip.compress(json.dumps(snapshot(datetime.now(UTC))).encode())
        )
        (cwd / "households.csv").write_text(households())
        (cwd / "kogi.csv").write_text(kogi())
        demo(cwd)
    flow()
    results()
