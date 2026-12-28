"""Measure the MCLK return from the drilled plot and break AMP_EN barrels one by one."""

from collections import defaultdict
from pathlib import Path
import sys, json
import shapely as s
from verify import copper, holes
from check_audio import read


def check(d):
    pads = json.loads((d / "pads.json").read_text())
    signals = read(d)
    tracks, vias = json.loads(Path(__file__).with_name("routing.json").read_text())
    plated = list(holes(d, "PTH"))
    plain = list(holes(d, "NPTH"))
    assert {(x, y) for x, y, _ in plated} == {(x, y) for _, x, y in vias}
    voids = s.union_all([s.Point(x, y).buffer(r, 64) for x, y, r in plated + plain])
    pieces = [list(s.get_parts(copper(d, side + "_Cu") - voids)) for side in "FB"]
    indexes = [s.STRtree(a) for a in pieces]

    def hit(l, x, y):
        i = indexes[l].query(s.Point(x, y), predicate="intersects")
        assert len(i) == 1, (l, x, y)
        return (l, int(i[0]))

    def conn(without):
        links = defaultdict(set)
        for x, y, r in plated:
            if (x, y) == without:
                continue
            a, b = [hit(i, x + r + 0.04, y) for i in (0, 1)]
            links[a].add(b)
            links[b].add(a)
        return links

    def group(links, tag):
        start = hit(0, *pads[tag])
        seen = set()
        work = [start]
        while work:
            p = work.pop()
            if p in seen:
                continue
            seen.add(p)
            work.extend(links[p])
        return seen

    links = conn(None)

    def joined(net, tag):
        return {k for k, v in signals.items() if v == net and hit(0, *pads[k]) in group(links, tag)}

    expected = {"U1.22", "R37.1", "U8.5", "U8.7"}
    assert joined("AMP_EN", "R37.1") == expected
    faults = {}
    for n, x, y in vias:
        if n != "AMP_EN":
            continue
        links = conn((x, y))
        retained = joined(n, "R37.1")
        assert expected - {"U1.22"} <= retained
        faults[f"{x},{y}"] = sorted(retained)
    assert faults and any("U1.22" not in group for group in faults.values())
    links = conn(None)
    gnd = group(links, "U5.33")
    assert all(hit(0, *pads[t]) in gnd for t in ["U5.14", "J3.2", "J3.5", "R37.2"])
    rear = s.union_all([pieces[1][i] for layer, i in gnd if layer == 1])
    main = []
    stub = []
    for net, l, _, a, b in tracks:
        if net != "BOOT":
            continue
        assert l == "F"
        (main if max(a[1], b[1]) <= pads["U1.21"][1] + 1e-5 else stub).append(s.LineString([a, b]))
    clock = s.line_merge(s.union_all(main))
    branch = s.line_merge(s.union_all(stub))
    assert clock.geom_type == "LineString" and branch.geom_type == "LineString"
    # Both runs share 0.15 mm under U1.21. Count this on the clock only.
    junction = clock.intersection(branch)
    assert junction.geom_type == "Point" and junction.distance(s.Point(*pads["U1.21"])) < 0.16
    for line, tag in [(clock, "U5.28"), (clock, "U1.21"), (branch, "TP5.1"), (branch, "R2.2")]:
        assert line.distance(s.Point(*pads[tag])) < 0.04
    print(
        json.dumps(
            dict(
                direct_mm=round(clock.length, 4),
                fixture_branch_mm=round(branch.length, 4),
                ground_below_mm=round(clock.intersection(rear).length, 4),
                ground_below_pct=round(clock.intersection(rear).length / clock.length * 100, 2),
                amp_enable_barrel_open_reachable_from_R37=faults,
                bench_tested=False,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]))
