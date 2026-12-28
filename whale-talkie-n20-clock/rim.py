"""Recompute rim and bolt registration from the saved board and exported films.
Nominal interface study, not a case drawing or a stack tolerance analysis.
"""

from pathlib import Path
import csv, json, math, sys
from kicad_mcp import sexpr as sx
import pcbnew as k
import shapely as s
from verify import holes, primitives, local, copper, gp, geometry


def child(t, key):
    return next(a for a in t if type(a) == list and a[0] == key)


def clock(x, y):
    return math.degrees(math.atan2(x, -y)) % 360


def turn(v, a):
    x, y = v
    t = math.radians(a)
    return x * math.cos(t) + y * math.sin(t), -x * math.sin(t) + y * math.cos(t)


def check_poses(poses, origin):
    ring = {}
    from verify import MOUNTS

    for name, expected in MOUNTS.items():
        x, y, _ = poses[name]
        assert math.dist((x, y), expected) < 2e-6
        assert 4.89999 <= 29 - math.dist((x, y), origin) <= 6.5
        ring[name] = [x, y]
    angles = sorted(clock(x - origin[0], y - origin[1]) % 360 for x, y in ring.values())
    assert all(85 <= b - a <= 155 for a, b in zip(angles, angles[1:] + [angles[0] + 360]))
    # Test facing and offset independently; check both the low nose and outer pad on the curved rim.
    for name, tangent, radius, angle, axis in [
        ("J3", 0, 23.38, -30, (-1, 0)),
        ("J1", 0, 25.60, 0, (0, 1)),
        ("SW2", 0, 24.70, 30, (0, 1)),
    ]:
        a, b, t = poses[name]
        local_xy = turn((a - origin[0], b - origin[1]), -angle)
        assert math.dist(local_xy, (tangent, radius)) < 0.000003, (name, local_xy)
        assert math.dist(turn(axis, t), turn((0, 1), angle)) < 1e-6, name
        ring[name] = [a, b, t]
    assert math.dist(poses["SW1"][:2], origin) < 1e-6
    return ring


def interior(courts, profile):
    # Check the complete transformed courtyards, not just origins or nominal bodies.
    core = profile.buffer(-2)
    gaps = {}
    for r, g in courts.items():
        if r in ("J1", "J3", "SW2"):
            continue
        if r == "J2":
            assert g.difference(core).within(s.box(6.15,26,8,35.52)) and g.distance(profile.boundary) > .82, ("2 mm component border",r)
            gaps[r] = round(g.distance(profile.boundary),5)
            continue
        assert core.covers(g), ("2 mm component border", r)
        gaps[r] = round(g.distance(profile.boundary), 5)
    assert len(gaps) == 95
    return gaps


def courts(b):
    for f in b.GetFootprints():
        name = f.GetReference()
        if name.startswith("H"):
            continue
        f.BuildCourtyardCaches()
        p = f.GetCourtyard(k.F_CrtYd)
        assert p.OutlineCount()
        loops = []
        for j in range(p.OutlineCount()):
            path = p.Outline(j)
            loops.append(
                s.Polygon(
                    [
                        (path.CPoint(i).x / 1e6 - 100, path.CPoint(i).y / 1e6 - 50)
                        for i in range(path.PointCount())
                    ]
                )
            )
        yield name, s.union_all(loops)


def check_rim_rules(board, outline):
    # Read KiCad's saved polygons back; a keepout with the right name but
    # wrong location, a missing strip, or a widened port window must fail.
    pieces = []
    for rule in board.Zones():
        if not rule.GetZoneName().startswith("rim-2mm-"):
            continue
        poly = rule.Outline()
        assert poly.OutlineCount() == 1 and not poly.HasHoles()
        path = poly.Outline(0)
        pieces.append(
            s.Polygon(
                [
                    (path.CPoint(i).x / 1e6 - 100, path.CPoint(i).y / 1e6 - 50)
                    for i in range(path.PointCount())
                ]
            )
        )
    coverage = s.union_all(pieces)
    strip = outline - outline.buffer(-2)
    strip -= s.box(6.15,26,8,35.52)
    coverage = coverage & strip
    windows = []
    for a, lo, hi in [(-30, -5.35, 5.35), (0, -6.25, 6.25), (30, -5.1, 5.1)]:
        pts = [turn(p, a) for p in [(lo, 23), (hi, 23), (hi, 33), (lo, 33)]]
        windows.append([(x + 32, y + 32) for x, y in pts])
    from verify import MOUNTS

    for xy in MOUNTS.values():
        strip -= s.Point(*xy).buffer(3.42, 128)
    for pts in windows:
        strip -= s.Polygon(pts)
    # Zone tessellation and 1 micron simplify tolerance, both directions.
    assert coverage.buffer(0.002).covers(strip) and strip.buffer(0.002).covers(coverage)
    assert coverage.disjoint(outline.buffer(-2.01))
    windows.append([(6.15,26),(8,26),(8,35.52),(6.15,35.52)])
    return windows


def main(d):
    board = d / "talk.kicad_pcb"
    b = k.LoadBoard(str(board))
    tree = sx.load_file_checked(board)
    poses = {}
    for f in b.GetFootprints():
        x, y = k.ToMM(f.GetPosition())
        poses[f.GetReference()] = (round(x - 100, 6), round(y - 50, 6), f.GetOrientationDegrees())
    for row in csv.DictReader((d / "positions.csv").open()):
        x, y, a = poses[row["Ref"]]
        assert math.dist((x + 100, -y - 50), (float(row["PosX"]), float(row["PosY"]))) < 0.000002
        assert abs(math.remainder(float(row["Rot"]) - a, 360)) < 0.00001 and row["Side"] == "top"
    profile, slot, usable = geometry()
    # Two R29 arcs, an R2.6 wire seat, two R1 lips and the R2.1 cord ends.
    arcs = [g for g in primitives(d, "Edge_Cuts") if isinstance(g, gp.Arc)]
    rim = [g for g in arcs if math.dist(local(g.cx, g.cy), (32, 32)) < .00001]
    radii = sorted(math.hypot(g.x1-g.cx, g.y1-g.cy) for g in arcs)
    assert len(rim) == 2 and math.dist(radii, [1,1,2.1,2.1,2.6,29,29]) < .0002
    assert all(abs(math.hypot(g.x2-g.cx, g.y2-g.cy)-29)<.000003 for g in rim)
    assert math.dist(copper(d, "Edge_Cuts").bounds, tuple(z + t for z,t in zip(profile.bounds,(-.025,-.025,.025,.025)))) < 0.0001
    origin = (32, 32)
    windows = check_rim_rules(b, profile)
    ring = check_poses(poses, origin)
    negative = []
    for name, idx, delta in [
        ("J1", 0, 0.25),
        ("J3", 2, 180),
        ("J3", 0, 0.15),
        ("SW2", 2, 2),
        ("H1", 1, -1),
        ("H2", 0, 0.25),
        ("H3", 1, 0.25),
        ("SW1", 1, 1),
    ]:
        alt = list(poses[name])
        alt[idx] += delta
        try:
            check_poses({**poses, name: alt}, origin)
        except AssertionError:
            negative.append(name)
        else:
            raise AssertionError("missed " + name)
    np = list(holes(d, "NPTH"))
    mounts = [(x, y) for x, y, r in np if r == 1.7]
    assert len(mounts) == 3
    # Read the candidate hand model in plan. 6.7 mm is the head plus radial margin, not the bore.
    projections = []
    for obj in tree:
        if not (isinstance(obj, list) and obj[0] == "gr_circle" and child(obj, "layer")[1] == "Dwgs.User"):
            continue
        c, e = [tuple(map(float, child(obj, q)[1:])) for q in ("center", "end")]
        projections.append((c[0] - 100, c[1] - 50, math.dist(c, e)))
    assert len(projections) == 4 and (32, 32, 10) in projections
    from shapely.affinity import rotate

    # Nominal 29 x 36 mm pack; clockwise looking through the front.
    pack = rotate(s.box(16.60, 12.65, 45.60, 48.65), 6, origin=(31.1, 30.65))
    assert profile.contains(pack)
    assert pack.distance(s.box(51.65, 25.4, 57.05, 38.6)) > 5
    mask = copper(d, "F_Mask")
    lands = mask - s.union_all([s.Point(x, y).buffer(r + 0.002, 64) for x, y, r in np])
    copper_layers = [copper(d, i + "_Cu") for i in "FB"]
    ct = dict(courts(b))
    measured = {}
    for name in ("H1", "H2", "H3"):
        q = poses[name][:2]
        u = s.Point(q)
        assert min(math.dist(q, m) for m in mounts) < 0.00072
        assert min(math.dist((*q, 2.85), t) for t in projections) < 0.000002
        nearest, ref = min((g.distance(u), r) for r, g in ct.items())
        limits = dict(
            nearest_courtyard=nearest,
            front_lands=u.distance(lands),
            slot=u.distance(slot),
            cell=u.distance(pack),
            rim=u.distance(profile.exterior),
            copper=min(u.distance(m) for m in copper_layers),
        )
        assert min(limits.values()) > 3.35, (name, limits)
        measured[name] = dict(
            nearest_ref=ref, head_edge_gaps_mm={r: round(v - 2.85, 4) for r, v in limits.items()}
        )
    assert all(pack.distance(s.Point(q)) >= 4.0 for q in mounts)
    assert all(pack.distance(s.Point(x, y)) > r + 0.30 for x, y, r in np)
    assert pack.distance(slot) > 2.5
    assert not s.box(17.5, 10, 46.5, 46).disjoint(s.Point(poses["H1"][:2]).buffer(3.35))
    negative.append("cell too far north")
    # Read the actual footprint drawings. Positive A rotates counterclockwise on the page.
    bodies = {}
    for f in tree:
        if not (isinstance(f, list) and f[0] == "footprint"):
            continue
        ref = child(f, "property")[2]
        if ref not in ("J3", "SW2", "J1", "J2"):
            continue
        shapes = []
        for g in f:
            if not (
                isinstance(g, list)
                and g[0] in ("fp_poly", "fp_rect", "fp_line")
                and child(g, "layer")[1] == "F.Fab"
            ):
                continue
            if g[0] == "fp_poly":
                pts = [list(map(float, p[1:])) for p in child(g, "pts")[1:]]
            else:
                pts = [list(map(float, child(g, w)[1:])) for w in ("start", "end")]
            if g[0] == "fp_rect":
                pts = list(s.box(*pts[0], *pts[1]).exterior.coords)
            x, y, a = poses[ref]
            q = [(x + i, y + j) for i, j in [turn(p, a) for p in pts]]
            shapes.append(s.LineString(q) if g[0] == "fp_line" else s.Polygon(q))
        bodies[ref] = shapes
    # Nominal connector only, not the cable housing. The opening faces -X.
    header = s.union_all(bodies["J2"]).convex_hull
    assert profile.covers(header) and 1.319 < header.distance(profile.exterior) < 1.321
    nose, body = sorted(bodies["J3"], key=lambda q: q.area)
    assert abs(body.area - 12 * 6.4) < 0.0001 and abs(nose.area - 10) < 0.0001
    nose_gap = nose.distance(profile)
    assert 0.37998 < nose_gap < 0.38002
    # The low nose can foul the laminate. An inward shift larger than the nominal gap must fail.
    from shapely.affinity import translate

    assert translate(nose, *turn((0.4, 0), poses["J3"][2])).intersects(profile)
    negative.append("jack inward 0.40")
    # The local axis through the barrel shoulder and front face must meet the center.
    mid = s.Point(nose.centroid)
    line = s.LineString([body.centroid, mid])
    dx, dy = mid.x - body.centroid.x, mid.y - body.centroid.y
    miss = abs(dx * (mid.y - 32) - dy * (mid.x - 32)) / line.length
    assert miss < 0.000003 and mid.distance(s.Point(origin)) > 30
    pad5 = next(p for p in b.FindFootprintByReference("J3").Pads() if p.GetNumber() == "5")
    px, py = k.ToMM(pad5.GetPosition())
    jack_pad = next(g for g in s.get_parts(lands) if g.covers(s.Point(px - 100, py - 50)))
    assert abs(jack_pad.area - 3.0) < 0.00002
    pad_gap = jack_pad.distance(profile.exterior)
    assert pad_gap > 0.30
    assert len(bodies["SW2"]) == 16
    # Housing and solder tabs finish by local y=2.1. The slider alone protrudes.
    x, y, a = poses["SW2"]
    fixed = []
    moving = []
    for t in bodies["SW2"]:
        vals = [turn((u - x, v - y), -a)[1] for u, v in t.coords]
        (moving if max(vals) > 2.11 else fixed).append(t)
    fixed = s.union_all(fixed)
    lever = s.union_all(moving)
    assert profile.buffer(-2).covers(fixed) and profile.covers(lever)
    assert len(bodies["J1"]) == 1
    usb = bodies["J1"][0]
    assert abs(usb.bounds[3] - 61.05) < 1e-5
    from shapely.affinity import rotate

    # Check both end stops and the swept tab. Use the footprint-local frame.
    tab = rotate(lever, a, origin=(x, y))
    assert math.dist(tab.bounds, (x - 2, y + 1.8, x - 0.5, y + 3.8)) < 1e-5
    sweep = rotate(s.box(x - 2, y + 1.8, x + 2, y + 3.8), -a, origin=(x, y))
    assert profile.covers(sweep)
    tip = [
        rotate(s.LineString([(x + i, y + 3.8), (x + j, y + 3.8)]), -a, origin=(x, y))
        for i, j in [(-2, -0.5), (0.5, 2)]
    ]

    recess = [
        round(sweep.distance(profile.exterior), 4),
        round(max(29 - t.distance(s.Point(origin)) for t in tip), 4),
    ]
    assert 0.42 < recess[0] <= recess[1] < 0.51

    # Conservative gauges with full widths from the jack shoulder, USB shell
    # and lever root, respectively. The plug moulds actually start farther out.
    def gauge_box(ref, theta, start, width):
        u, v = poses[ref][:2]
        return rotate(s.box(u - width / 2, v + start, u + width / 2, v + start + 18), -theta, origin=(u, v))

    gauges = [gauge_box("J3", -30, 6, 10), gauge_box("J1", 0, 3.45, 12.35), gauge_box("SW2", 30, 1.8, 8)]
    gauge_gaps = [round(a.distance(b), 4) for a, b in zip(gauges, gauges[1:])]
    assert min(gauge_gaps) > 0 and gauges[0].disjoint(profile) and gauges[1].disjoint(profile)
    for i, g in enumerate(gauges):
        ref = ("J3", "J1", "SW2")[i]
        assert all(g.disjoint(court) for name, court in ct.items() if name != ref)
    # A further 0.50 mm outward puts the exposed land inside the copper edge rule.
    test_pad = translate(jack_pad, *turn((0, 0.50), -30))
    assert test_pad.distance(profile.exterior) < 0.30
    negative.append("jack outward 0.50")
    gaps = interior(ct, usable)
    for ref in ["J2", "U1", "C18", "RT1"]:
        try:
            interior({**ct, ref: translate(ct[ref], 8 if ref == "U1" else -8)}, usable)
        except AssertionError as e:
            assert e.args[0] == ("2 mm component border", ref)
            negative.append("outward " + ref)
        else:
            raise AssertionError(ref)
    # Resolve actual mask openings for every pad. Only jack, battery and USB anchors can cross the line.
    regions = list(s.get_parts(lands))
    distance = {}
    edge_pads = {}
    for f in b.GetFootprints():
        ref = f.GetReference()
        if ref.startswith("H"):
            continue
        for pad in f.Pads():
            if not pad.GetNumber():
                continue
            x, y = k.ToMM(pad.GetPosition())
            pt = s.Point(x - 100, y - 50)
            g = next(g for g in regions if g.covers(pt))
            gap = g.distance(profile.exterior)
            distance[ref] = min(gap, distance.get(ref, 100))
            if gap < 2:
                edge_pads[ref + "." + pad.GetNumber()] = round(gap, 5)
    assert len(distance) == 98 and set(edge_pads) == {"J3.2", "J3.5", "J1.9", "J1.10", "J2.3", "J2.4"}, edge_pads
    assert min(edge_pads.values()) > 0.30
    assert all(1.93 < edge_pads[f"J2.{i}"] < 1.95 for i in (3,4))
    assert distance["RT1"] >= 3.9
    assert all(usable.buffer(-2).covers(s.Point(x, y).buffer(rad)) for x, y, rad in np if rad == 0.525)
    # J3 front peg is part of the edge interface, with a separate board-web check.
    posts = [s.Point(x, y).buffer(rad, 128) for x, y, rad in np if rad == 0.75]
    assert len(posts) == 2 and min(p.distance(profile.exterior) for p in posts) > 1.25
    assert sum(usable.buffer(-2).covers(p) for p in posts) == 1
    assert abs(pad_gap - edge_pads["J3.5"]) < 0.00001
    assert abs(edge_pads["J3.5"] - edge_pads["J3.2"]) < 0.00001
    assert min(p.distance(pack) for p in posts) > 0.65
    assert pack.distance(s.box(51.65, 22.75, 64, 41.25)) > 5
    result = dict(
        poses_mm={**ring, "J2": poses["J2"]},
        board_mm=[58, 58],
        outer_area_mm2=round(profile.area, 3),
        axes_from_down_deg={"J3": -30, "J1": 0, "SW2": 30},
        jack_locator_min_web_mm=round(min(p.distance(profile.exterior) for p in posts), 5),
        jack_locator_to_pack_mm=round(min(p.distance(pack) for p in posts), 5),
        outward_trial_pad_inset_mm=round(test_pad.distance(profile.exterior), 5),
        J2_nominal_body_to_edge_mm=round(header.distance(profile.exterior),5),
        border_mm=2,
        front_rim_windows_mm=windows,
        non_port_courtyards_mm=gaps,
        first_mask_opening_mm={r: round(d, 5) for r, d in distance.items()},
        exceptions_front_pads_mm=edge_pads,
        plug_and_switch_gaps_mm=gauge_gaps,
        cell_to_antenna_mm=round(pack.distance(s.box(51.65, 25.4, 57.05, 38.6)), 4),
        mount_web_mm=[round(s.Point(q).distance(profile.exterior) - 1.7, 5) for q in mounts],
        seat_to_slot_mm=round(min(s.Point(q).distance(slot) for q in mounts) - 3.35, 5),
        head_diameter_mm=5.7,
        reserved_diameter_mm=6.7,
        NPTH_diameter_mm=3.4,
        head_projections=measured,
        jack_body_axis_offset_mm=round(miss, 7),
        pack_corners_mm=[[round(v, 6) for v in q] for q in list(pack.exterior.coords)[:-1]],
        pack_to_slot_mm=round(pack.distance(slot), 5),
        pack_to_edge_mm=round(pack.distance(profile.exterior), 5),
        pack_to_reserve_mm=round(
            min(pack.distance(s.Point(poses[n][:2])) - 3.35 for n in ["H1", "H2", "H3"]), 4
        ),
        jack_nose_to_laminate_mm=round(nose_gap, 5),
        jack_first_pad_to_rim_mm=round(pad_gap, 5),
        switch_fixed_inset_min_mm=round(fixed.distance(profile.exterior), 5),
        switch_tip_recess_range_mm=recess,
        switch_tip_recess_mm=[round(t.distance(profile.exterior), 4) for t in tip],
        USB_centerline_projection_mm=round(usb.bounds[3] - 61, 5),
        negative_controls=negative,
        physical_fit=False,
        case_release=False,
    )
    print(result)
    (d / "rim.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
