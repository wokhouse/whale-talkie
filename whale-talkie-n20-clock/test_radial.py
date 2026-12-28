"""N20 registration test: derive plug axis and webs from the drill export alone."""

from pathlib import Path
import math, sys, json
from verify import holes

CENTER = (32, 32)
N17 = {"H1": (39.35, 8.10), "H2": (53.50, 44.95), "H3": (9.45, 43.0)}


def check(drill):
    seats = [(x, y) for x, y, r in drill if r == 1.7]
    locators = [(x, y) for x, y, r in drill if r == 0.75]
    assert len(seats) == 3 and len(locators) == 2
    inner, outer = sorted(locators, key=lambda v: math.dist(v, CENTER))
    dx, dy = [a - b for a, b in zip(outer, inner)]
    length = math.hypot(dx, dy)
    assert abs(length - 7) < 0.0015
    off = abs(dx * (inner[1] - 32) - dy * (inner[0] - 32)) / length
    tilt = math.degrees(math.atan2(dx, dy))
    assert off < 0.005 and abs(tilt + 30) < 0.012, ("non-radial jack or asymmetric ports", off, tilt)
    report = {}
    for ref, old in N17.items():
        q = min(seats, key=lambda pt: math.dist(pt, old))
        gain = math.dist(old, CENTER) - math.dist(q, CENTER)
        assert abs(gain - 1) < 0.00072 and math.dist(q, old) < (1.17 if ref == "H2" else 1.01), (ref, gain, q)
        report[ref] = dict(web_mm=round(27.3 - math.dist(q, CENTER), 5), gain_mm=round(gain, 5), drill_mm=q)
    return dict(seats=report, locator_axis_offset_mm=round(off, 6), from_vertical_deg=round(tilt, 6))


if __name__ == "__main__":
    drill = list(holes(Path(sys.argv[1]), "NPTH"))
    result = check(drill)
    for rad in (0.75, 1.7):
        changed = [(x + 0.25 if r == rad else x, y, r) for x, y, r in drill]
        try:
            check(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(("missed bad drill set", rad))
    print(json.dumps(result, indent=2))
