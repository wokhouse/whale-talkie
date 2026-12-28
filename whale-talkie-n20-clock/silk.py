"""N20. Text is KiCad stroke artwork; positions here use the front-view datum."""

import math, json
from circuit import HERE, setup

WIDTH, HEIGHT = 1.0, 1.16
ink = json.loads((HERE / "marks.json").read_text())
DOTS = ink["dots"]
MAP = ink["rear"]
FRONT = ink["labels"]
CREDITS = ("github.com/wokhouse/whale-talkie", "Jade Fung  2026  revision N20")
STROKES = []
HATCH_MM = 0.45
TRACKING = {"PTT": (-0.95, 0.03, 0.97), "TX": (-0.5, 0.5), "3V3": (-1.02, 0, 1.02)}


def entries():
    assert set(MAP) == set(setup()) | {"DNP"}
    for name, (x, y, a) in FRONT.items():
        pts = zip(name, TRACKING[name], strict=True) if name in TRACKING else [(name, 0)]
        for c, dx in pts:
            yield "F", c, x + dx * math.cos(math.radians(a)), y - dx * math.sin(math.radians(a)), a
    for name, (x, y) in MAP.items():
        yield "B", name, x, y, 0
    assert "".join(q[0] for q in ink["credit"]) == "".join(CREDITS).replace(" ", "")
    for ch, x, y, a in ink["credit"]:
        yield "B", ch, x, y, a


def apply(b, k, xy, point, mark, mm):
    for i, (face, name, x, y, a) in enumerate(entries()):
        t = mark(k.PCB_TEXT(b), f"legend{i}")
        t.SetLayer(k.F_SilkS if face == "F" else k.B_SilkS)
        t.SetMirrored(face == "B")
        t.SetText(name)
        t.SetTextSize(point(WIDTH, HEIGHT))
        t.SetTextThickness(mm(0.15))
        t.SetPosition(xy(x, y))
        t.SetKeepUpright(False)
        t.SetTextAngleDegrees(a)
        b.Add(t)
    for n, (x, y) in DOTS.items():
        g = mark(k.PCB_SHAPE(b, k.SHAPE_T_CIRCLE), "dot" + n)
        g.SetLayer(k.F_SilkS)
        g.SetCenter(xy(x, y))
        g.SetEnd(xy(x + 0.14, y))
        g.SetFilled(True)
        g.SetWidth(mm(0.15))
        b.Add(g)
    for j, (face, a, c) in enumerate(STROKES):
        g = mark(k.PCB_SHAPE(b, k.SHAPE_T_SEGMENT), "silk-edge" + str(j))
        g.SetLayer(k.F_SilkS if face == "F" else k.B_SilkS)
        g.SetStart(xy(*a))
        g.SetEnd(xy(*c))
        g.SetWidth(mm(0.15))
        b.Add(g)
