"""Check the KiCad boards against drilled copper. Do not use the solver's route list."""

import hashlib, json, sys
from math import dist
from pathlib import Path
from itertools import combinations
import pcbnew as k
import shapely as s

sys.path.insert(0, str(Path("control").resolve()))
from verify import copper, holes
from rim import courts


def plane(d, pads):
    parts = []
    pts = list(holes(d, "PTH"))
    voids = s.union_all([s.Point(x, y).buffer(r, 64) for x, y, r in pts + list(holes(d, "NPTH"))])
    for layer in "FB":
        parts.append(list(s.get_parts(copper(d, layer + "_Cu") - voids)))
    tree = [s.STRtree(x) for x in parts]

    def pick(i, x, y):
        (hit,) = tree[i].query(s.Point(x, y), predicate="intersects")
        return i, int(hit)

    live = {pick(0, *pads["U1.27"])}
    edges = [{pick(i, x, y + r + 0.04) for i in (0, 1)} for x, y, r in pts]
    for _ in range(len(edges)):
        n = len(live)
        for a in edges:
            if a & live:
                live |= a
        if len(live) == n:
            break
    assert pick(0, *pads["U5.33"]) in live
    return [s.union_all([parts[j][i] for j, i in live if j == layer]) for layer in range(2)]


def xy(v):
    x, y = k.ToMM(v)
    return (round(x - 100, 5), round(y - 50, 5))


def read(d):
    b = k.LoadBoard(str(d / "talk.kicad_pcb"))
    pads = {}
    poses = {}
    tracks = []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        poses[ref] = (
            *xy(fp.GetPosition()),
            round(fp.GetOrientationDegrees() % 360, 4),
            fp.IsFlipped(),
            fp.IsDNP(),
        )
        for p in fp.Pads():
            pads[f"{ref}.{p.GetNumber()}"] = xy(p.GetPosition())
    ts = b.Tracks()
    for j in range(ts.size()):
        if ts[j].Type() == k.PCB_VIA_T:
            continue
        t = k.Cast_to_PCB_TRACK(ts[j])
        assert t.GetLayer() in [k.F_Cu, k.B_Cu]
        tracks.append(
            (t.GetNetname(), int(t.GetLayer() == k.B_Cu), s.LineString([xy(t.GetStart()), xy(t.GetEnd())]))
        )
    return pads, poses, tracks, dict(courts(b))


def fingerprint(d, name):
    return hashlib.sha256((d / name).read_bytes()).hexdigest()


def check(d):
    old = Path("control")
    p0, q0, _, _ = read(old)
    pads, pose, t, ct = read(d)
    front, rear = plane(d, pads)
    assert q0.keys() == pose.keys() and pose["R17"][-1]
    moved = {r: v[:3] for r, v in pose.items() if q0[r] != v}
    assert set(moved) == (set() if d.name in ("control", "fixed", "fixture") else {"R2", "TP5"})
    # This is only a plan-view screen, not an installed probe accessibility model.
    probe_offset = dist(pose["TP5"][:2], pose["SW1"][:2])
    assert all(v == p0[key] for key, v in pads.items() if key.split(".")[0] not in moved)
    for name in ["talk.kicad_sch", "BOM.csv"]:
        assert fingerprint(old, name) == fingerprint(d, name)
    diag = json.loads((d / "drc.json").read_text())
    assert all(not diag[f] for f in ["violations", "schematic_parity", "unconnected_items", "ignored_checks"])
    erc = json.loads((d / "erc.json").read_text())
    assert (
        not erc["ignored_checks"]
        and erc["sheets"]
        and all(not sheet["violations"] for sheet in erc["sheets"])
    )
    m = [line for net, l, line in t if net == "BOOT" and not l]
    assert len(m) == sum(net == "BOOT" for net, l, line in t)
    main = s.line_merge(s.union_all([line for line in m if line.bounds[3] <= pads["U1.21"][1]]))
    branch = s.line_merge(s.union_all([line for line in m if line.bounds[3] > pads["U1.21"][1]]))
    for z, tags in [(main, ("U1.21", "U5.28")), (branch, ("TP5.1", "R2.2"))]:
        assert (
            z.geom_type == "LineString"
            and z.is_simple
            and all(z.distance(s.Point(pads[r])) < 0.04 for r in tags)
        )
    assert (main & branch).geom_type == "Point"
    saved = json.loads((d / "returns.json").read_text())
    under = (main & rear).length
    assert (
        abs(saved["direct_mm"] - main.length) < 0.0001
        and abs(saved["fixture_branch_mm"] - branch.length) < 0.0001
    )
    assert abs(saved["ground_below_mm"] - under) < 0.0001
    shield = s.box(38.05, 25.4, 51.65, 38.6)
    aux = {}
    for net in ["BCLK", "LRCLK", "AUDIO_DIN"]:
        segments = [(g, front if l else rear) for n, l, g in t if n == net]
        aux[net] = round(
            100 * sum((g & ref).length for g, ref in segments) / sum(g.length for g, _ in segments), 2
        )
    clear = sorted((round(a.distance(b), 6), i, j) for (i, a), (j, b) in combinations(ct.items(), 2))
    assert clear[0][0] > 0.0499 and not any(g < 0.07999 and {i, j} & set(moved) for g, i, j in clear)
    h = s.union_all([ct["R2"], ct["TP5"]]).convex_hull
    report = dict(
        pcb=fingerprint(d, "talk.kicad_pcb"),
        moved=moved,
        R2_angle_deg=round((pose["R2"][2] + 180) % 360 - 180, 1),
        length_mm=round(main.length, 5),
        branch_mm=round(branch.length, 5),
        ground_mm=round(under, 5),
        ground_pct=round(100 * under / main.length, 2),
        longest_gap_mm=round(max(x.length for x in s.get_parts(main - rear)), 5),
        uncovered_spans_mm=[round(x.length, 5) for x in s.get_parts(main - rear)],
        branch_ground_pct=round(100 * (branch & rear).length / branch.length, 2),
        other_audio_return_pct=aux,
        shield_pct=round(100 * (rear & shield).area / shield.area, 2),
        min_gap=clear[0],
        local_gap=next(row for row in clear if set(row[1:]) & {"R2", "TP5"}),
        local_hull_mm2=round(h.area, 5),
        box_slack_mm2=round(h.envelope.area - h.minimum_rotated_rectangle.area, 5),
        rotated_slack_mm2=round(h.minimum_rotated_rectangle.area - h.area, 5),
        pcb_tracks_mm=round(sum(g.length for n, l, g in t), 4),
        plated=len(list(holes(d, "PTH"))),
    )
    report.update(TP5_to_cap_axis_mm=round(probe_offset, 5), TP5_under_cap_plan=probe_offset < 10)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    check(Path(sys.argv[1]))
