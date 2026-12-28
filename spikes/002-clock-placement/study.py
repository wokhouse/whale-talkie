"""N20-clock local routing experiment. From the frozen input only. Dimensions in mm."""

import hashlib, json, sys, shutil
from pathlib import Path

here = Path(__file__).resolve().parent
base = here / "control"
sys.path.insert(0, str(base))
from evolve import Cell, lands as lands

assert (
    hashlib.sha256((base / "SHA256SUMS").read_bytes()).hexdigest()
    == "7be61552ae1245e8d74631323d6283226d09ece55456d8693fdc538fc213acf0"
)
for row in (base / "SHA256SUMS").read_text().splitlines():
    sha, f = row.split(maxsplit=1)
    assert hashlib.sha256((base / f).read_bytes()).hexdigest() == sha, f


def load(n):
    return json.loads((base / (n + ".json")).read_text())


tr, vi = load("routing")
pos = load("placement")


def path(n, l, pts, width=0.16):
    return [[n, l, width, list(a), list(b)] for a, b in zip(pts, pts[1:]) if tuple(a) != tuple(b)]


def corridor():
    # Indexing is deliberately specific to the sealed N20 input above.
    omit = {78, 79, 261, 262, 263, 264, 320, 321, 322, 765, 766, 767, 768, *range(690, 695), *range(894, 901)}
    q = [t for i, t in enumerate(tr) if i not in omit]
    v = [p for j, p in enumerate(vi) if j not in {47, 48, 184, 235}]
    q += path(
        "BOOT",
        "F",
        [(38.75, 32.4), (36.5, 32.4), (32.88, 28.78), (28.58, 28.78), (25.15, 25.35), (24.7, 25.35)],
    )
    q += path("PTT_N", "F", [(28, 29.75), (31.74, 29.75)])
    q += path("PTT_N", "B", [(31.74, 29.75), (34.6, 29.75)])
    q += path("PTT_N", "F", [(34.6, 29.75), (36, 29.75)])
    v += [["PTT_N", 31.74, 29.75], ["PTT_N", 34.6, 29.75]]
    q += path(
        "RED",
        "B",
        [
            (28.85, 27.75),
            (29.47, 28.37),
            (31.93, 28.37),
            (32.05, 28.49),
            (33.32, 28.49),
            (34, 29.17),
            (35.52, 29.17),
            (37.5, 31.15),
            (39.7, 31.15),
            (41.6, 33.05),
            (41.6, 35.25),
        ],
    )
    q += path(
        "V33",
        "B",
        [
            (28.55, 30.9),
            (33.5, 30.9),
            (34.08, 30.32),
            (36.05, 30.32),
            (37.65, 31.92),
            (39.05, 31.92),
            (39.32, 32.19),
            (39.32, 33.72),
            (44.9, 39.3),
        ],
        0.28,
    )
    v += [
        ["GND", 32.24, 30.28],
        ["GND", 27.06, 28.60],
        ["GND", 37.32, 32.98],
        ["GND", 35.06, 31.625],
        ["GND", 40, 32.45],
    ]
    v.append(["GND", 40, 30.5])
    q += path("GND", "F", [(40, 32.45), (40, 30.5)], 0.28)
    q += path("SDA", "F", [(38.75, 30), (38.6, 30), (36.87, 31.73), (36.68, 31.73)])
    q += path("SDA", "B", [(36.68, 31.73), (36.68, 32.85), (36.32, 33.21), (35.96, 33.21), (35, 32.25)])
    q += path("SCL", "B", [(28.4, 27.2), (27.63, 27.97), (27.63, 28.68), (29.2, 30.25)])
    q += path("SCL", "F", [(29.2, 30.25), (31.25, 32.3), (31.25, 33.45)])
    v += [["SDA", 36.68, 31.73], ["SCL", 29.2, 30.25]]
    return q, v


def write(d, n, data):
    (d / (n + ".json")).write_text(json.dumps(data, indent=1) + "\n")


def validate(p):
    return cell.validate(p)


def solve(mode, seed):
    return cell.solve(mode, seed)


def pocket(q, v):
    # Jog the control escape locally. Keep all four barrels in the same order, including on fault tests.
    q = [a for a in q if a not in (tr[913], tr[914])]
    q += path("AMP_EN", "B", [(38.65, 36.3), (34.3, 36.3)])
    q += path("AMP_EN", "F", [(34.3, 36.3), (34.3, 36.65), (31.55, 39.4)])
    v = [["AMP_EN", 34.3, 36.3] if a == vi[240] else a for a in v]
    return q, v


def branch(q, v, p, marks, sol):
    q, v = pocket(q, v)
    validate(dict(p, R2=sol["R2"], TP5=sol["TP5"]))
    p.update(R2=sol["R2"], TP5=sol["TP5"])
    marks["labels"]["IO0"] = [37.12, 40.18, -90]
    marks["rear"].update(R2=[36.1, 38.4], TP5=[38.4, 38.8])
    q = [t for t in q if not (t[0] == "BOOT" and max(t[3][1], t[4][1]) > 32.4) and t != tr[161]]
    q += path("BOOT", "F", sol["path"])
    q += path("V33", "F", [(36.1, 37.1), (35.15, 37.1)], 0.21)
    q += path("V33", "F", sol["feed"], 0.21)
    return q, v


cell = Cell(base / "talk.kicad_pcb", pos, *pocket(*corridor()))


def materialize(d, solution=None, stitch=False):
    assert d.resolve() != base.resolve() and not (d / "talk.kicad_pcb").exists()
    d.mkdir(exist_ok=True)
    for f in base.iterdir():
        if f.suffix in (".py", ".sh") or f.name in (
            "original.png",
            "windows.json",
            "mini-lands.json",
            "parts.pretty",
            "requirements.txt",
            "stock.csv",
        ):
            if f.is_dir():
                shutil.copytree(f, d / f.name, dirs_exist_ok=True)
            else:
                shutil.copy2(f, d / f.name)
    p = pos.copy()
    marks = load("marks")
    q, v = corridor()
    marks["rear"]["SW1"] = [31.32, 32]
    if solution:
        q, v = branch(q, v, p, marks, solution)
    if stitch:
        # The main clock score alone missed a BCLK regression. Tie the rear island under BCLK.
        v.append(["GND", 33.95, 25.75])
    write(d, "placement", p)
    write(d, "routing", [q, v])
    write(d, "marks", marks)


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        for mode in ("ortho", "free"):
            runs = [solve(mode, seed) for seed in (42, 157, 2026)]
            sol = min([s for stats, s in runs], key=lambda v: v["score"])
            print(mode, sol)
            d = here / mode
            materialize(d, sol)
            write(d, "search", runs)
            if mode == "ortho":
                materialize(here / "stitch", sol, stitch=True)
            if mode == "free":
                tilt = min(
                    (stats["best_tilt"] for stats, _ in runs if stats["best_tilt"]), key=lambda v: v["score"]
                )
                print("tilted check", tilt)
                materialize(here / "tilt", tilt)
    elif sys.argv[1] == "tune":
        materialize(here / "tune")
        materialize(here / "retained", stitch=True)
    else:
        raise SystemExit("use compare or tune in scratch only")
