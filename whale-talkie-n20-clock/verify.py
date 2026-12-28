"""Independent photo-plot check, local XY in mm from N13 virtual origin. Fail on unknown geometry."""

import collections
import csv
import itertools
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import gerbonara.graphic_primitives as gp
import shapely as s
from gerbonara import ExcellonFile, GerberFile
from gerbonara.utils import MM

from circuit import setup, contract
from routes import route
import pcbnew as k


def local(x, y):
    return round(x - 100, 6), round(-y - 50, 6)


def geom(p):
    if isinstance(p, gp.Circle):
        return s.Point(*local(p.x, p.y)).buffer(p.r, 32)
    if isinstance(p, gp.Line):
        u = local(p.x1, p.y1)
        v = local(p.x2, p.y2)
        return (s.Point(u) if u == v else s.LineString([u, v])).buffer(p.width / 2, 32)
    if isinstance(p, gp.Arc):
        a = math.atan2(p.y1 - p.cy, p.x1 - p.cx)
        b = math.atan2(p.y2 - p.cy, p.x2 - p.cx)
        sweep = -((a - b) % (2 * math.pi)) if p.clockwise else (b - a) % (2 * math.pi)
        rad = math.hypot(p.x1 - p.cx, p.y1 - p.cy)
        return s.LineString(
            [
                local(
                    p.cx + rad * math.cos(a + i * sweep / 1024), p.cy + rad * math.sin(a + i * sweep / 1024)
                )
                for i in range(1025)
            ]
        ).buffer(p.width / 2, 32)
    if isinstance(p, gp.Rectangle):
        # Gerbonara 1.6.3 Rectangle.to_arc_poly returns a bounding box, not the polygon.
        # KiCad RotRect macro angles are CCW in the Gerber frame. Flip only in local().
        a, b = math.cos(p.rotation), math.sin(p.rotation)
        return s.Polygon(
            [
                local(p.x + a * x - b * y, p.y + b * x + a * y)
                for x, y in [
                    (-p.w / 2, -p.h / 2),
                    (p.w / 2, -p.h / 2),
                    (p.w / 2, p.h / 2),
                    (-p.w / 2, p.h / 2),
                ]
            ]
        )
    assert isinstance(p, gp.ArcPoly), p
    pts = p.approximate_arcs(0.0005).outline if any(p.arc_centers) else p.outline
    return s.Polygon([local(x, y) for x, y in pts]).buffer(0)


def primitives(d, name):
    ger = GerberFile.open(d / "plots" / f"talk-{name}.gbr")
    return [p for o in ger.objects for p in o.to_primitives(unit=MM)]


def copper(d, name):
    a = s.Polygon()
    batch = []
    for p in primitives(d, name):
        if p.polarity_dark:
            batch.append(geom(p))
        else:
            if batch:
                a = s.union_all([a, *batch], grid_size=0.000001)
                batch = []
            a = a.difference(geom(p))
    return s.union_all([a, *batch], grid_size=0.000001)


def holes(d, kind):
    exc = ExcellonFile.open(d / "plots" / f"talk-{kind}.drl")
    for o in exc.objects:
        (p,) = o.to_primitives(unit=MM)
        assert isinstance(p, gp.Circle)
        yield (*local(p.x, p.y), round(p.r, 6))


def audit_mini(bd, nodes, masks, paste, foils):
    # Electrical identity by Espressif Table 3 and F2 functions, not the part generator.
    active = {
        3: "V33",
        4: "PTT_N",
        8: "EN",
        9: "RX_PDM",
        11: "RAW_CLK",
        10: "JACK",
        16: "SCL",
        18: "SDA",
        13: "AUDIO_DIN",
        14: "BCLK",
        15: "LRCLK",
        21: "BOOT",
        22: "AMP_EN",
        30: "RED",
        31: "CONT",
        32: "GREEN",
        34: "BLUE",
        35: "RX0",
        36: "TX0",
    }
    for i in range(1, 56):
        tag = "U1." + str(i)
        n = nodes[tag]
        if i in (1, 2, 27) or i >= 38:
            assert n == "GND", tag
        elif i in active:
            assert active[i] == n, tag
        else:
            assert n.startswith("unconnected-"), (tag, n)
    module = bd.FindFootprintByReference("U1")
    assert module.GetValue() == "ESP32-MINI-1-N4" and len(module.Pads()) == 63
    expected = {}
    # Four corner pairs and pitch check using pin 1 and the upper right, Fig 3.
    for p in module.Pads():
        n = int(p.GetNumber())
        x, y = k.ToMM(p.GetPosition())
        x, y = round(y - 50 - 32 + 24, 6), round(58.05 - (x - 100), 6)  # inverse into the DXF frame
        if n <= 13:
            a, b = 18.1, 8.45 + 0.8 * (n - 1)
        elif n <= 27:
            a, b = 18.8 + 0.8 * (n - 14), 19.3
        elif n <= 40:
            a, b = 29.9, 18.05 - 0.8 * (n - 28)
        elif n <= 54:
            a, b = 29.2 - 0.8 * (n - 41), 7.2
        else:
            assert n == 55 and x in (22.5, 24, 25.5) and y in (11.75, 13.25, 14.75)
            a, b = x, y
        assert abs(x - a) < 1e-5 and abs(y - b) < 1e-5 and (x, y) not in expected, (n, x, y)
        expected[x, y] = n
    # Compare the real F.Mask and F.Paste aperture boundaries with the independent manufacturer DXF.
    raw = json.loads(Path(__file__).with_name("mini-lands.json").read_text())
    area = s.box(38.05, 25.4, 51.65, 38.6)
    ideal = s.union_all([s.Polygon([(57.05 - y, 32 + x) for x, y in q]) for q in raw])
    assert len(s.get_parts(ideal)) == 63 and len(expected) == 63
    delta = []
    for film in (masks[0], paste[0]):
        observed = area.intersection(film)
        delta.append(ideal.symmetric_difference(observed).area)
        assert len(s.get_parts(observed)) == 63 and delta[-1] < 0.0001, (delta, len(s.get_parts(observed)))
    assert ideal.difference(foils[0]).area < 0.0001
    zones = [z for z in bd.Zones() if z.GetZoneName() == "antenna"]
    assert {z.GetLayer() for z in zones} == {k.F_Cu, k.B_Cu}
    assert all(
        z.GetIsRuleArea()
        and z.GetDoNotAllowPads()
        and z.GetDoNotAllowVias()
        and z.GetDoNotAllowTracks()
        and z.GetDoNotAllowZoneFills()
        for z in zones
    )
    return dict(
        mpn=module.GetValue(),
        terminal_count=55,
        apertures_each=63,
        aperture_area_deltas_mm2=[round(v, 6) for v in delta],
        antenna_rules=len(zones),
    )


MOUNTS = {"H1": (39.136102, 9.080592), "H2": (52.333434, 44.934691), "H3": (10.348768, 42.561576)}


def geometry():
    # Independent geometric construction: remove the wire gauge circle,
    # then round both external lips by erosion and dilation (1 mm).
    disk = s.Point(32, 32).buffer(29, 2048)
    raw = disk - s.Point(3.03, 30.76).buffer(2.6, 512)
    outer = raw.buffer(-1, 512).buffer(1, 512)
    slot = s.LineString([(30.4, 7.3), (33.6, 7.3)]).buffer(2.1, 512)
    return outer, slot, outer - slot


def verify(d):
    bd = k.LoadBoard(str(d / "talk.kicad_pcb"))
    assert bd.GetCopperLayerCount() == 2
    assert len(bd.Zones()) == 15 and sum(z.GetIsRuleArea() for z in bd.Zones()) == 13
    rims = [z for z in bd.Zones() if z.GetZoneName().startswith("rim-2mm-")]
    assert len(rims) == 3
    for z in rims:
        assert z.GetIsRuleArea() and z.GetLayer() == k.F_Cu and z.GetDoNotAllowFootprints()
        assert not any(
            (
                z.GetDoNotAllowPads(),
                z.GetDoNotAllowVias(),
                z.GetDoNotAllowTracks(),
                z.GetDoNotAllowZoneFills(),
            )
        )
    for z in bd.Zones():
        if z.GetIsRuleArea():
            assert z.GetZoneName().startswith("rim-2mm-") or z.GetZoneName() in ("antenna", "cord", *MOUNTS)
        else:
            assert z.IsFilled()
    assert {(bd.GetLayerName(z.GetLayer()), z.GetNetname()) for z in bd.Zones() if not z.GetIsRuleArea()} == {
        ("F.Cu", "GND"),
        ("B.Cu", "GND"),
    }
    model = setup()
    nodes = {}
    expected = contract()
    samples = []
    pos = {}
    ph = set()
    np = set()
    assert {f.GetReference() for f in bd.GetFootprints()} == set(model) | set(MOUNTS)
    for f in bd.GetFootprints():
        r = f.GetReference()
        if r in MOUNTS:
            assert f.IsLocked() and len(f.Pads()) == 1
            for bits in (k.FP_BOARD_ONLY, k.FP_EXCLUDE_FROM_BOM, k.FP_EXCLUDE_FROM_POS_FILES):
                assert f.GetAttributes() & bits
            hole = next(iter(f.Pads()))
            assert not hole.GetNumber() and not hole.GetNetname()
            assert (
                hole.GetAttribute() == k.PAD_ATTRIB_NPTH and hole.GetDrillShape() == k.PAD_DRILL_SHAPE_CIRCLE
            )
            assert tuple(k.ToMM(hole.GetDrillSize())) == (3.4, 3.4)
            x, y = k.ToMM(hole.GetPosition())
            assert math.dist((x - 100, y - 50), MOUNTS[r]) < 0.000003
            np.add((round(x - 100, 6), round(y - 50, 6), 1.7))
            continue
        part = model[r]
        assert part["package"] == f.GetFPIDAsString().split(":")[1]
        fields = {q.GetName(): q.GetText() for q in f.GetFields()}
        assert (
            fields.get("MPN", "") == part["mpn"]
            and fields["Population"] == part["fit"]
            and fields.get("JLCPCB", "") == part["code"]
        ), r
        assert (
            f.GetValue() == part["value"]
            and f.IsFlipped() == (part["side"] == "B")
            and f.IsDNP() == (part["fit"] == "DNP")
        ), r
        for pad in f.Pads():
            x, y = k.ToMM(pad.GetPosition())
            x = round(x - 100, 6)
            y = round(y - 50, 6)
            radius = pad.GetDrillSize().x / 2e6
            if radius:
                (np if pad.GetAttribute() == k.PAD_ATTRIB_NPTH else ph).add((x, y, radius))
            if not pad.GetNumber():
                continue
            tag = r + "." + pad.GetNumber()
            n = pad.GetNetname()
            nodes[tag] = n
            pos[tag] = (x, y)
            assert n == expected[tag] if expected[tag] else n.startswith("unconnected-"), (tag, n)
            samples.append((tag, 3 if f.IsFlipped() else 0, x, y, radius))
    assert set(nodes) == set(expected)
    # Hand-audited functions. Catch swapped gates even if sheet + board change together.
    for n, tags in {
        "V33": "U1.3 U3.5 U4.8 MK1.1 C5.1 D1.1 R8.1",
        "GND": "U1.1 U1.2 U1.27 U1.38 U1.55 SW1.1 SW1.2 U4.4 MK1.2 MK1.5 MK1.6 MK1.7 MK1.8 C5.2 J2.1 U2.5 U2.11 RT1.2 R36.2 R6.2 R4.2 SW2.3",
        "PTT_N": "U1.4 SW1.3 SW1.4 U9.7 R8.2",
        "RX_PDM": "U1.9 U4.3 R4.1",
        "RAW_CLK": "U1.11 U4.2",
        "MIC_OE_N": "U10.4 U4.1 U4.7 R41.2",
        "MIC_DATA": "MK2.4 MK1.4 U4.5 R5.1",
        "MIC_CLK": "R7.2 MK2.3 MK1.3 R6.1",
        "CLK_DRV": "U4.6 R7.1",
        "CE_N": "U2.4 R16.2 R17.1",
        "BAT": "J2.2 U2.2",
        "SYS": "U2.1 U3.1 R16.1 SW2.1",
        "RUN": "SW2.2 U3.3",
        "TS": "U2.6 R36.1",
        "NTC": "RT1.1 U7.2 U7.5 R30.2",
        "CE_ALLOW_N": "Q1.3 R17.2",
        "VBUS": "J1.2 J1.5 U2.10 D2.5 D3.5",
        "CC1": "J1.3 RN2.1 D2.3",
        "CC2": "J1.4 RN2.4 D3.3",
    }.items():
        for tag in tags.split():
            assert nodes[tag] == n, (tag, n)
    assert model["R17"]["fit"] == "DNP" and model["R16"]["fit"] == "SMT"
    assert model["D1"]["xy"] == (32, 27) and model["SW1"]["xy"] == (32, 32)
    assert all(p["side"] == "F" for p in model.values()) and model["U1"]["xy"] == (47.55, 32)
    assert len(samples) == len(nodes) + 8 and sum(t == "U1.55" for t, *_ in samples) == 9
    seg, via = route(pos, expected)
    tracks = bd.Tracks()
    assert len(seg) + len(via) == tracks.size()
    assert sum(tracks[i].Type() == k.PCB_VIA_T for i in range(tracks.size())) == len(via)
    assert all(
        tracks[i].GetLayer() in (k.F_Cu, k.B_Cu)
        for i in range(tracks.size())
        if tracks[i].Type() == k.PCB_TRACE_T
    )
    for report in ("drc", "erc"):
        issues = json.loads((d / (report + ".json")).read_text())
        assert not issues["ignored_checks"], report
        if report == "drc":
            assert (
                not issues["violations"]
                and not issues["schematic_parity"]
                and not issues["unconnected_items"]
            )
        else:
            assert issues["sheets"] and all(not sheet["violations"] for sheet in issues["sheets"])
    sheet = ET.parse(d / "nets.xml")
    sheetmap = {
        p.get("ref") + "." + p.get("pin"): n.get("name") for n in sheet.findall(".//nets/net") for p in n
    }
    assert sheetmap == nodes
    drills = list(holes(d, "PTH"))
    plain = list(holes(d, "NPTH"))
    assert len(drills) == len(set(drills)) and set(drills) == ph | {(x, y, 0.100) for n, x, y in via}
    assert len(plain) == 7 and not ph and len(np) == 7
    for x, y, r in np:
        assert sum(abs(t - r) < 1e-6 and math.dist((x, y), (a, b)) < 0.00072 for a, b, t in plain) == 1
    assert sorted(r for a, b, r in plain) == [0.525, 0.525, 0.75, 0.75, 1.7, 1.7, 1.7]
    voids = s.union_all([s.Point(x, y).buffer(r, 64) for x, y, r in drills + plain])
    outer, slot, profile = geometry()
    assert outer.boundary.distance(slot) > 2.10
    film = copper(d, "Edge_Cuts")
    assert film.hausdorff_distance(profile.boundary) < 0.029
    assert len(s.get_parts(film)) == 2
    assert all(len(i.interiors) == 1 for i in s.get_parts(film))
    # Five tangent outer arcs, plus two semicircles and two straight sides of the cord slot.
    from kicad_mcp import sexpr as sx

    native = sx.load_file_checked(d / "talk.kicad_pcb")
    edge = [g for g in native if isinstance(g, list) and ["layer", "Edge.Cuts"] in g]
    assert collections.Counter(g[0] for g in edge) == {"gr_arc": 7, "gr_line": 2}
    # KiCad rounds arc centres separately from endpoints on export. Require
    # one and only one partner within 0.1 micron at every join, plus two
    # complete loops and the independently constructed profile above.
    ends = [p for arc in primitives(d, "Edge_Cuts") for p in [local(arc.x1, arc.y1), local(arc.x2, arc.y2)]]
    assert len(ends) == 18 and all(sum(math.dist(a, b) < 0.0001 for b in ends) == 2 for a in ends)
    layers = ["F_Cu", "B_Cu"]
    foils = [copper(d, n) for n in layers]
    metal = [g - voids for g in foils]
    assert all(slot.distance(g) >= 2.49999 for g in foils), "cord copper clearance"
    assert all(profile.buffer(-0.300).covers(g) for g in foils)
    assert all(s.Point(x, y).distance(g) >= r + 0.195 for x, y, r in plain for g in foils)
    groups = {}
    idx = []
    pieces = []
    for layer, cu in enumerate(metal):
        arr = list(s.get_parts(cu))
        idx.append(s.STRtree(arr))
        pieces.append(arr)
        for i in range(len(arr)):
            groups[layer, i] = layer, i

    def find(i):
        if groups[i] != i:
            groups[i] = find(groups[i])
        return groups[i]

    def hit(layer, pt):
        ix = idx[layer].query(pt, predicate="intersects")
        assert len(ix) == 1, (layer, pt, ix)
        return (layer, int(ix[0]))

    for x, y, r in drills:
        pt = s.Point(x, y)
        ring = pt.buffer(r + 0.075, 64).difference(pt.buffer(r + 0.005, 64))
        root = find(hit(0, s.Point(x + r + 0.04, y)))
        for layer, cu in enumerate(metal):
            key = hit(layer, s.Point(x + r + 0.04, y))
            assert pieces[layer][key[1]].covers(ring), (x, y, layer)
            groups[find(key)] = root
    joins = collections.defaultdict(set)
    opposite = collections.defaultdict(set)
    for tag, layer, x, y, r in samples:
        node = find(hit(layer, s.Point(x + (r + 0.04 if r else 0), y)))
        joins[node].add(nodes[tag])
        opposite[nodes[tag]].add(node)
    wrong = {k: v for k, v in joins.items() if len(v) > 1}
    splits = {k: v for k, v in opposite.items() if len(v) > 1}
    assert not wrong and not splits, (wrong, splits)
    extras = {find(g) for g in groups} - joins.keys()
    assert not extras, [(t, pieces[t[0]][t[1]].area) for t in extras][:8]
    assert len(joins) == len(set(nodes.values()))
    assert len(foils) == 2 and len(opposite["GND"]) == len(opposite["V33"]) == 1
    front, back = [
        s.union_all([poly for j, poly in enumerate(pieces[i]) if find((i, j)) in opposite["GND"]])
        for i in (0, 1)
    ]
    # Charge pump bypass must return directly on the component side, not via the rear pour.
    pump = [hit(0, s.Point(*pos[tag])) for tag in ("U5.9", "C14.2", "C17.2", "C18.2", "U5.33")]
    assert len(set(pump)) == 1, ("split pump return", pump)
    radio_window = s.box(38.05, 25.4, 51.65, 38.6)
    for l in foils:
        assert (l & s.box(51.65, 22.75, 64, 41.25)).area == 0  # touching the boundary is legal
        assert min(l.distance(s.Point(q)) for q in MOUNTS.values()) > 3.35
    coverage = round(100 * back.intersection(radio_window).area / radio_window.area, 2)
    for n, x, y in via:
        assert find(hit(0, s.Point(x + 0.15, y))) in opposite[n]
    masks = [copper(d, side + "_Mask") for side in "FB"]
    paste = [copper(d, side + "_Paste") for side in "FB"]
    via_holes = s.union_all([s.Point(x, y).buffer(0.100, 64) for _, x, y in via])
    # A plated via is not a rear component. Rear mask clears only the switch and jack locators and three M3 bores. No rear paste.
    assert (
        len(s.get_parts(masks[1])) == len(plain)
        and not masks[1].intersects(foils[1])
        and masks[1].difference(voids.buffer(0.001)).is_empty
    )
    assert paste[1].is_empty and all(not f.IsFlipped() for f in bd.GetFootprints())
    assert len(drills) == len(via)
    module = s.box(38.05, 25.4, 57.05, 38.6)
    assert profile.covers(module) and profile.boundary.distance(module) >= 2
    assert bd.FindFootprintByReference("U1").GetOrientationDegrees() == -90
    for i, xy in enumerate([(36, 34.25), (28, 34.25), (36, 29.75), (28, 29.75)], 1):
        assert pos["SW1." + str(i)] == xy
    assert model["MK1"]["mpn"] == "MSM261DHT006"
    assert min(via_holes.distance(m) for m in masks + paste if not m.is_empty) >= 0.10
    for side in range(2):
        assert not via_holes.intersects(masks[side]), (masks[side] & via_holes).bounds
        assert not voids.intersects(paste[side]), (paste[side] & voids).bounds
        ink = copper(d, "FB"[side] + "_Silkscreen")
        assert not ink.intersects(masks[side])
    for tag, l, x, y, r in samples:
        ref = tag.split(".")[0]
        g = s.Point(x, y)
        assert masks[int(l == 1)].distance(g) < 0.01, tag
        if ref in ("U5", "U8"):
            # Check mask and stencil independently, including split EP windows.
            if tag in ("U5.33", "U8.11"):
                box = (
                    s.box(x - 1.38, y - 1.38, x + 1.38, y + 1.38)
                    if ref == "U5"
                    else s.box(x - 0.84, y - 1.72, x + 0.84, y + 1.72)
                )
                windows = list(s.get_parts(paste[0] & box))
                assert len(windows) == (4 if ref == "U5" else 6), (tag, len(windows))
                ratio = sum(q.area for q in windows) / (masks[0] & box).area
                assert (0.70 < ratio < 0.73) if ref == "U5" else (0.77 < ratio < 0.80), (tag, ratio)
                continue
            fp = bd.FindFootprintByReference(ref)
            pad = next(q for q in fp.Pads() if q.GetNumber() == tag.split(".")[1])
            assert sorted(k.ToMM(pad.GetSize())) == [0.25, 0.70 if ref == "U5" else 0.60]
            for layer, target in (
                (masks[0], (0.29, 0.74) if ref == "U5" else (0.37, 0.72)),
                (paste[0], (0.23, 0.66) if ref == "U5" else (0.24, 0.60)),
            ):
                q = next(v for v in s.get_parts(layer) if v.covers(g))
                x0, y0, x1, y1 = q.bounds
                assert math.dist(sorted((x1 - x0, y1 - y0)), target) < 0.0001, (tag, q.bounds)
                assert math.dist(((x0 + x1) / 2, (y0 + y1) / 2), (x, y)) < 0.00001
        assert (paste[int(l == 1)].distance(g) < 0.1) == (model[ref]["fit"] == "SMT"), tag
    with (d / "positions.csv").open() as file:
        pos = list(csv.DictReader(file))
    assert len(pos) == len({p["Ref"] for p in pos}) and {p["Ref"] for p in pos} == {
        r for r, z in model.items() if z["fit"] == "SMT"
    }
    for row in pos:
        part = model[row["Ref"]]
        x, y = part["xy"]
        assert abs(float(row["PosX"]) - 100 - x) < 1e-5 and abs(float(row["PosY"]) + 50 + y) < 1e-5
        assert (float(row["Rot"]) - part["angle"]) % 360 == 0 and row["Side"] == (
            "top" if part["side"] == "F" else "bottom"
        )
    result = dict(
        mount_bore_to_foil_mm=[
            round(min(g.distance(s.Point(x, y)) - 1.7 for x, y, r in plain if r == 1.7), 4) for g in foils
        ],
        rim_to_foil_mm=[round(outer.boundary.distance(g), 4) for g in foils],
        slot_to_first_paste_mm=round(slot.distance(paste[0]), 4),
        slot_to_first_front_opening_mm=round(slot.distance(masks[0]), 4),
        slot_to_exposed_front_copper_mm=round(slot.distance(masks[0] & foils[0]), 4),
        layers=bd.GetCopperLayerCount(),
        slot_mm=[7.4, 4.2],
        bridge_min_mm=round(outer.boundary.distance(slot), 4),
        slot_to_copper_mm=round(min(g.distance(slot) for g in foils), 4),
        slot_to_inlet_mm=round(s.Point(23.65, 11.62).distance(slot), 4),
        ground_under_module_shield_pct=coverage,
        references=len(model),
        size_mm=[58, 58],
        radio=audit_mini(bd, nodes, masks, paste, foils),
        esp_body_mm=list(module.bounds),
        esp_edge_clearance_mm=round(profile.boundary.distance(module), 4),
        rear_paste_mm2=paste[1].area,
        rear_exposed_copper_mm2=(masks[1] & foils[1]).area,
        top_ports_mm=[[23.65, 11.62], [50.7, 18.02]],
        front_hand_leads=sorted(r for r in model if model[r]["fit"] == "HAND"),
        terminals=len(nodes),
        numbered_lands=len(samples),
        routed_nets=len(set(expected.values()) - {""}),
        isolated_NCs=sum(not n for n in expected.values()),
        conductors=len(joins),
        front_SMT=sum(p["Side"] == "top" for p in pos),
        rear_SMT=sum(p["Side"] == "bottom" for p in pos),
        segments=len(seg),
        vias=len(via),
        plated=len(drills),
        nonplated=len(plain),
        minimum_via_bore_to_mask_mm=round(min(via_holes.distance(m) for m in masks if not m.is_empty), 4),
        minimum_via_bore_to_paste_mm=round(min(via_holes.distance(m) for m in paste if not m.is_empty), 4),
    )
    print(json.dumps(result))
    (d / "checks.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
