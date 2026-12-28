"""Native KiCad interface plot, not a fabricated layer or substitute component model.
Isolate the real J1/J3/SW2 F.Fab outlines in an expendable copy. Use the original
profile, projection circles, and measured unplated holes. Labels are notes only.
"""

from pathlib import Path
import sys, math, tempfile, subprocess, json
from kicad_mcp import sexpr as sx
from circuit import ident
from verify import holes
from PIL import Image
import pymupdf as fitz


def get(t, key):
    return next(u for u in t if isinstance(u, list) and u[0] == key)


def interface(d):
    t = sx.load_file_checked(d / "talk.kicad_pcb")
    circles = [u for u in t if type(u) == list and u[0] == "gr_circle"]
    circle = next(u for u in circles if get(u, "layer")[1] == "Dwgs.User")
    txt = next(u for u in t if type(u) == list and u[0] == "gr_text" and u[1] == "HP")

    def line(q, w):
        get(get(q, "stroke"), "width")[1] = str(w)

    for g in [u for u in t if type(u) == list and u[0] in ("gr_arc", "gr_circle", "gr_line")]:
        plane = get(g, "layer")
        if plane[1] == "Edge.Cuts":
            line(g, 0.24)
        if plane[1] == "Dwgs.User":
            line(g, 0.16)
    counts = {}
    for f in [u for u in t if type(u) == list and u[0] == "footprint"]:
        name = get(f, "property")[2]
        if name not in ("J1", "J3", "SW2"):
            continue
        for q in f:
            if (
                isinstance(q, list)
                and q[0] in ("fp_rect", "fp_poly", "fp_line")
                and get(q, "layer")[1] == "F.Fab"
            ):
                get(q, "layer")[1] = sx.Quoted("User.1")
                line(q, 0.19)
                counts[name] = counts.get(name, 0) + 1
    assert counts == {"J1": 1, "J3": 2, "SW2": 16}

    def extra(q, label, plane):
        get(q, "layer")[1] = sx.Quoted(plane)
        get(q, "uuid")[1] = sx.Quoted(ident("rim/" + label))
        t.append(q)

    def ring(x, y, r, i):
        q = sx.clone(circle)
        get(q, "center")[1:] = [str(100 + x), str(50 + y)]
        get(q, "end")[1:] = [str(100 + x + r), str(50 + y)]
        line(q, 0.11)
        get(q, "fill")[1] = "yes"
        extra(q, i, "User.2")

    # Project the four measured solder lands onto the inspection layer only.
    segment = next(u for u in t if type(u) == list and u[0] == "gr_line")
    pads = json.loads((d / "pads.json").read_text())
    for tag, w, h in [("RT1.1", 1.6, 2.5), ("RT1.2", 1.6, 2.5)]:
        x, y = pads[tag]
        pts = [(x + a * w / 2, y + b * h / 2) for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]]
        for j, (one, two) in enumerate(zip(pts, pts[1:])):
            q = sx.clone(segment)
            for key, (u, v) in [("start", one), ("end", two)]:
                get(q, key)[1:] = [str(round(u + 100, 6)), str(round(v + 50, 6))]
            line(q, 0.2)
            extra(q, tag + str(j), "User.1")
    for i, (x, y, r) in enumerate(sorted(holes(d, "NPTH"))):
        ring(x, y, r, str(i))
    for label, x, y, rot, h in [
        ("TRRS", 15.0, 61.445, -30, 1.5),
        ("USB-C", 32, 64.25, 0, 1.5),
        ("POWER", 49.65, 61.75, 30, 1.5),
        ("AMP", 15.55, 20.90, 0, 1.25),
        ("NTC", 16.8, 37.3, 0, 1.25),
        ("PTT", 32, 32, 0, 2),
        ("M3", 39.14, 13.65, 0, 1.28),
        ("M3", 47.29, 44.93, 0, 1.28),
        ("M3", 15.40, 42.56, 0, 1.28),
    ]:
        a = sx.clone(txt)
        a[1] = sx.Quoted(label)
        get(a, "at")[1:] = [str(x + 100), str(y + 50), str(rot)]
        font = get(get(a, "effects"), "font")
        get(font, "size")[1:] = [str(h), str(h)]
        get(font, "thickness")[1] = str(round(h * 0.155, 5))
        extra(a, label + str(x), "User.2" if label == "M3" else "User.1")
    with tempfile.TemporaryDirectory() as path:
        q = Path(path) / "interface.kicad_pcb"
        sx.dump_file(t, q)
        assert sx.load_file_checked(q) == t
        subprocess.run(
            [
                "kicad-cli",
                "pcb",
                "export",
                "svg",
                "--mode-single",
                "--black-and-white",
                "--exclude-drawing-sheet",
                "--page-size-mode",
                "1",
                "-l",
                "User.1,User.2,User.Drawings,Edge.Cuts",
                "-o",
                str(d / "rim.svg"),
                str(q),
            ],
            check=True,
        )
    with fitz.open(d / "rim.svg") as doc:
        clip = fitz.Rect(96, 48, 168, 120) * fitz.Matrix(72 / 25.4, 72 / 25.4)
        doc[0].get_pixmap(matrix=fitz.Matrix(8, 8), clip=clip).save(d / "rim.png")
    with Image.open(d / "rim.png") as im:
        assert im.width > 1495 and abs(im.height - im.width) <= 1
        for x, y, r in holes(d, "NPTH"):
            assert min(im.getpixel((round((x + 4) * im.width / 72), round((y + 2) * im.height / 72)))) < 200


if __name__ == "__main__":
    interface(Path(sys.argv[1]).resolve())
