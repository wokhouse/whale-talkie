"""Write a new board via an isolated KiCad MCP call; source projects are read-only."""

import asyncio
import math
import json
import sys
import uuid
from pathlib import Path

import pcbnew as k
from kicad_mcp.server import mcp

from circuit import HERE, setup, ident, W, H, contract, first_pin

F, B = k.F_Cu, k.B_Cu
MM = k.FromMM


def point(x, y):
    return k.VECTOR2I(MM(x), MM(y))


def xy(x, y):
    return point(100 + x, 50 + y)


def mark(item, label):
    item.SetUuid(k.KIID(ident(label)))
    return item


stock = {
    "SOIC8": "Package_SO/SOIC-8_3.9x4.9mm_P1.27mm",
    "R0603": "Resistor_SMD/R_0603_1608Metric",
    "Link0603": "Resistor_SMD/R_0603_1608Metric",
    "C0603": "Capacitor_SMD/C_0603_1608Metric",
    "C0805": "Capacitor_SMD/C_0805_2012Metric",
    "C1206": "Capacitor_SMD/C_1206_3216Metric",
    "SOT25": "Package_TO_SOT_SMD/SOT-23-5",
    "SOT505": "Package_SO/TSSOP-8_3x3mm_P0.65mm",
    "XY_PH2": "Connector_JST/JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal",
    "Slide": "Button_Switch_SMD/SW_SPDT_CK_JS102011SAQN",
}


def package(b, part):
    io = k.PCB_IO_KICAD_SEXPR()
    name = part["package"]
    if name in stock:
        lib, n = stock[name].split("/")
        f = io.FootprintLoad("/usr/share/kicad/footprints/" + lib + ".pretty", n)
    elif name in (
        "MINI1",
        "Thumb",
        "MSM261DHT006",
        "Leads",
        "Orange",
        "Optical",
        "DCK6",
        "Probe",
        "PJ342B",
        "DRC0010J",
        "Array2D02",
        "Array4D02",
        "Array4D03",
        "DDF8",
        "SC88",
        "FL32",
        "ESD323",
    ):
        f = k.FOOTPRINT(b)
        f.SetAttributes(k.FP_SMD)

        def land(i, x, y, w, h, paste=True, roundpad=False):
            p = k.PAD(f)
            p.SetNumber(str(i))
            p.SetPosition(point(x, y))
            p.SetSize(point(w, h))
            p.SetDrillSize(point(0, 0))
            p.SetShape(k.PAD_SHAPE_CIRCLE if roundpad else k.PAD_SHAPE_RECT)
            p.SetAttribute(k.PAD_ATTRIB_SMD)
            p.SetLayerSet(k.PAD.SMDMask() if paste else k.PAD.ConnSMDMask())
            f.Add(p)
            return p

        def round_corner(p):
            p.SetShape(k.PAD_SHAPE_ROUNDRECT)
            p.SetRoundRectRadiusRatio(0.05 / min(k.ToMM(p.GetSize())))

        def aperture(x, y, w, h):
            p = land("", x, y, w, h)
            layers = k.LSET()
            layers.AddLayer(k.F_Paste)
            p.SetLayerSet(layers)
            round_corner(p)

        if name == "FL32":
            # DM067.A top view. 0.40 pitch, nominal 0.20 x 0.40 terminations.
            body, court = (2, 2), (2.55, 2.55)
            for j in range(8):
                t = round(j * 0.4 - 1.4, 3)
                for i, (x, y) in enumerate([(-1.975, t), (t, 1.975), (1.975, -t), (-t, -1.975)]):
                    p = land(i * 8 + j + 1, x, y, *((0.7, 0.25) if i % 2 == 0 else (0.25, 0.7)), paste=False)
                    round_corner(p)
                    p.SetLocalSolderMaskMargin(MM(0.02))
                    aperture(x, y, *((0.66, 0.23) if i % 2 == 0 else (0.23, 0.66)))
            p = land(33, 0, 0, 2.75, 2.75, False)
            round_corner(p)
            p.SetLocalSolderMaskMargin(MM(-0.10))
            for x in (-0.68, 0.68):
                for y in (-0.68, 0.68):
                    aperture(x, y, 1.08, 1.08)
        if name == "DRC0010J":
            # TI 4218878/B; copper widened .01 to .25, retain .24 stencil.
            body, court = (1.5, 1.5), (1.95, 1.95)
            for j in range(5):
                for pin, x in [(1 + j, -1.4), (10 - j, 1.4)]:
                    p = land(pin, x, j * 0.5 - 1, 0.6, 0.25, paste=False)
                    round_corner(p)
                    p.SetLocalSolderMaskMargin(MM(0.06))
                    aperture(x, j * 0.5 - 1, 0.6, 0.24)
            p = land(11, 0, 0, 1.65, 2.4, False)
            p.SetShape(k.PAD_SHAPE_CUSTOM)
            p.SetAnchorPadShape(k.F_Cu, k.PAD_SHAPE_RECT)
            for dx in (-0.25, 0.25):
                for dy in (-1.45, 1.45):
                    tab = k.VECTOR_VECTOR2I()
                    for a, b in [(-0.125, -0.25), (0.125, -0.25), (0.125, 0.25), (-0.125, 0.25)]:
                        tab.push_back(point(dx + a, dy + b))
                    p.AddPrimitivePoly(k.F_Cu, tab, 0, True)
                    aperture(dx, math.copysign(1.53, dy), 0.25, 0.34)
            for y in (-0.63, 0.63):
                aperture(0, y, 1.5, 1.06)
        if name.startswith("Array"):
            # UNI-ROYAL JLC-01-015 pp.4–5: convex, isolated elements.
            body, pitch, count, dx, width, outer, inner = {
                "Array2D02": ((0.50, 0.50), 0.65, 2, 0.625, 0.75, 0.33, 0.33),
                "Array4D02": ((0.50, 1.0), 0.5, 4, 0.625, 0.75, 0.30, 0.30),
                "Array4D03": ((0.8, 1.6), 0.8, 4, 0.9, 0.8, 0.40, 0.40),
            }[name]
            court = (dx + width / 2 + 0.23, body[1] + 0.25)
            for i in range(count):
                y = (i - (count - 1) / 2) * pitch
                for pin, x in [(i + 1, -dx), (2 * count - i, dx)]:
                    round_corner(land(pin, x, y, width, outer if i in (0, count - 1) else inner))
        if name == "PJ342B":
            # XKB PJ-342B-TX-SMT rev A1 PCB Layout, looking down onto PCB.
            # Left-facing jack. Origin at centre of the 12 x 6.4 housing.
            body, court = (6, 3.2), (6.50, 4.85)
            for i, d, y in [
                (2, 2.2, -3.6),
                (3, 9.2, -3.6),
                (4, 11.5, -3.3),
                (5, 2.2, 3.6),
                (6, 5.5, 3.6),
                (7, 11, 3.6),
            ]:
                land(i, round(d - 6, 4), y, 1.5, 2.6 if i == 4 else 2)
            for d in (2.4, 9.4):
                p = land("", round(d - 6, 4), 0, 1.5, 1.5, False, True)
                p.SetAttribute(k.PAD_ATTRIB_NPTH)
                p.SetDrillSize(point(1.5, 1.5))
                p.SetLayerSet(k.PAD.UnplatedHoleMask())
            nose = k.PCB_SHAPE(f, k.SHAPE_T_RECT)
            nose.SetLayer(k.F_Fab)
            nose.SetStart(point(-8, -2.5))
            nose.SetEnd(point(-6, 2.5))
            nose.SetWidth(MM(0.05))
            f.Add(nose)
        if name == "ESD323":
            body, court = (0.85, 0.625), (1.65, 0.91)
            for i, x in enumerate((-1.1, 1.1), 1):
                land(i, x, 0, 0.6, 0.6).SetLocalSolderPasteMargin(MM(-0.05))
        if name == "DDF8":
            body, court = (0.8, 1.45), (2.075, 1.70)
            for i in range(4):
                for n, x in [(i + 1, -1.3), (8 - i, 1.3)]:
                    p = land(n, x, round(i * 0.65 - 0.975, 4), 1.05, 0.45)
                    round_corner(p)
                    p.SetLocalSolderMaskMargin(MM(0.045))
        if name == "SC88":
            body, court = (0.625, 1.05), (1.45, 1.325)
            for i in range(3):
                for n, x in [(i + 1, -0.9), (6 - i, 0.9)]:
                    p = land(n, x, i * 0.75 - 0.75, 0.6, 0.4 if i == 1 else 0.6)
                    if i != 1:
                        p.SetLocalSolderPasteMargin(MM(-0.05))
        if name == "MINI1":
            # Espressif v1.8 Figs 3 & 14, all dimensions in mm about the body centre.
            body = (6.6, 9.5)
            court = (6.9, 9.8)
            for j in range(13):
                for pad, x in ((1 + j, -5.9), (40 - j, 5.9)):
                    land(pad, x, round(-2.05 + 0.8 * j, 3), 0.8, 0.4)
            for j in range(14):
                for pad, y in ((14 + j, 8.8), (54 - j, -3.3)):
                    land(pad, round(-5.2 + 0.8 * j, 3), y, 0.4, 0.8)
            for x in (-1.5, 0, 1.5):
                for y in (1.25, 2.75, 4.25):
                    pad = land(55, x, y, 1, 1)
                    if (x, y) == (-1.5, 1.25):
                        # Exact 0.6 mm northwest chamfer; all nine lands are the same terminal.
                        pad.SetShape(k.PAD_SHAPE_CUSTOM)
                        pad.SetAnchorPadShape(k.F_Cu, k.PAD_SHAPE_RECT)
                        pad.SetSize(point(0.25, 0.25))
                        outline = k.VECTOR_VECTOR2I()
                        for dx, dy in [(-0.5, 0.1), (0.1, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]:
                            outline.push_back(point(dx, dy))
                        pad.AddPrimitivePoly(k.F_Cu, outline, 0, True)
            line = k.PCB_SHAPE(f, k.SHAPE_T_SEGMENT)
            line.SetLayer(k.F_Fab)
            line.SetStart(point(-6.6, -4.1))
            line.SetEnd(point(6.6, -4.1))
            line.SetWidth(MM(0.09))
            f.Add(line)
        if name == "MSM261DHT006":
            # N9 copper retained: check top-view MEMSensing DS-042 p.9 contact overlap in audit.py.
            for i, (x, y) in enumerate(
                [(0.425, 0.675), (0.425, -0.675), (-0.425, -0.675), (-0.425, 0.675)], 1
            ):
                land(i, x, y, 0.45, 0.95)
            for sign, i, j in [(1, 5, 6), (-1, 7, 8)]:
                land(i, 0, sign * 1.775, 1.3, 0.45)
                land(j, sign * 1.275, 0, 0.45, 2.3)
            body = (1.5, 2)
            court = (1.75, 2.25)
        if name == "Thumb":
            # Omron B3FS-1010P p.3: span 9.6/6.4 mm by 5.9/3.1 mm.
            for i, (x, y) in enumerate([(4, 2.25), (-4, 2.25), (4, -2.25), (-4, -2.25)], 1):
                land(i, x, y, 1.6, 1.4)
            body = (3, 3.15)
            court = (5.05, 3.4)
        if name == "Leads":
            land(1, -1.25, 0, 1.6, 2.5, False)
            land(2, 1.25, 0, 1.6, 2.5, False)
            body = (2.05, 1.25)
            court = (2.3, 1.5)
        if name in ("Orange", "Optical"):
            body, court = ((0.8 if name == "Orange" else 0.85), 0.4), (1.42, 0.77)
            for i, x in enumerate((-0.75, 0.75), 1):
                land(i, x, 0, 0.8, 0.8)
        if name == "DCK6":
            # TI 4214835/D p.26 of SCES417M.
            body, court = (0.625, 1.05), (1.81, 1.31)
            for i in range(3):
                for n, x in ((i + 1, -1.1), (6 - i, 1.1)):
                    round_corner(land(n, x, (i - 1) * 0.65, 0.90, 0.40))
        if name == "Probe":
            land(1, 0, 0, 1.45, 1.45, False, True)
            body = (0.725, 0.725)
            court = (0.95, 0.95)
        for layer, (dx, dy) in [(k.F_Fab, body), (k.F_CrtYd, court)]:
            q = k.PCB_SHAPE(f, k.SHAPE_T_RECT)
            q.SetLayer(layer)
            q.SetStart(point(-dx, -dy))
            q.SetEnd(point(dx, dy))
            q.SetWidth(MM(0.05))
            f.Add(q)
    else:
        f = io.FootprintLoad(str(HERE / "parts.pretty"), name)
    assert f, name
    drawings = f.GraphicalItems()
    remove = [drawings[i] for i in range(drawings.size()) if drawings[i].GetLayer() == k.F_SilkS]
    for obj in remove:
        f.Remove(obj)
    for field in f.GetFields():
        field.SetVisible(False)
    if name == "XY_PH2":
        # XYECONN XY-S2B-PH-SM4-TB: 1 x 3.5 tails, 1.5 x 3.5 ears,
        # 2.2 between rows. Preserve contact datum and 6.7 ear spacing.
        f.Models().clear()
        f.SetLibDescription("XYECONN XY-S2B-PH-SM4-TB; land diagram for C54582899")
        for p in f.Pads():
            if p.GetNumber() not in ("1", "2"):
                p.SetPosition(point(k.ToMM(p.GetPosition().x), 2.85))
                p.SetSize(point(1.5, 3.5))
            p.SetShape(k.PAD_SHAPE_RECT)
    f.SetFPIDAsString("Talk:" + name)
    f.SetReference("REF**")
    f.SetValue(name)
    mp = 3
    for p in list(f.Pads()):
        if name == "XY_PH2" and p.GetNumber() not in ["1", "2"]:
            p.SetNumber(str(mp))
            mp += 1
        if name == "Slide" and p.GetNumber() not in ["1", "2", "3"] and not p.GetDrillSize().x:
            p.SetNumber("")
            p.SetAttribute(k.PAD_ATTRIB_SMD)
        if name == "Link0603":
            p.SetLayerSet(k.PAD.ConnSMDMask())
        if name == "DLH10" and p.GetNumber():
            if p.GetNumber() != "11":
                # JLC trial width. Retain TI's .50 x .20 stencil aperture via a separate pad.
                p.SetSize(point(0.5, 0.25))
                p.SetLocalSolderMaskMargin(MM(0.02))
                p.SetShape(k.PAD_SHAPE_ROUNDRECT)
                p.SetRoundRectRadiusRatio(0.2)
                p.SetLayerSet(k.PAD.ConnSMDMask())
                ap = k.PAD(f)
                ap.SetNumber("")
                ap.SetAttribute(k.PAD_ATTRIB_SMD)
                ap.SetPosition(p.GetPosition())
                ap.SetSize(point(0.5, 0.2))
                ap.SetDrillSize(point(0, 0))
                ap.SetShape(k.PAD_SHAPE_ROUNDRECT)
                ap.SetRoundRectRadiusRatio(0.25)
                only = k.LSET()
                only.AddLayer(k.F_Paste)
                ap.SetLayerSet(only)
                f.Add(ap)
            else:
                p.SetLocalSolderMaskMargin(MM(0.05))
        if name == "Slide" and p.GetDrillSize().x:
            p.SetSize(point(1.05, 1.05))
            p.SetDrillSize(point(1.05, 1.05))
    return f


def project(dest):
    pro = json.loads(Path("/usr/share/kicad/template/kicad.kicad_pro").read_text())
    pro["meta"]["filename"] = "talk.kicad_pro"
    cfg = pro["board"]["design_settings"]
    cfg.setdefault("rule_severities", {}).update(
        {
            s: "warning"
            for s in [
                "missing_courtyard",
                "track_not_centered_on_via",
                "tuning_profile_track_geometries",
                "footprint_filters_mismatch",
                "footprint_type_mismatch",
            ]
        }
    )
    pro.setdefault("erc", {}).setdefault("rule_severities", {}).update(
        {
            s: "warning"
            for s in [
                "single_global_label",
                "four_way_junction",
                "simulation_model_issue",
                "footprint_filter",
            ]
        }
    )
    cfg["rules"].update(
        min_clearance=0.15,
        min_silk_text_height=1.0,
        min_silk_text_thickness=0.15,
        min_track_width=0.15,
        min_via_diameter=0.40,
        min_through_hole_diameter=0.20,
        min_via_annular_width=0.10,
        min_hole_clearance=0.20,
        min_hole_to_hole=0.25,
        min_copper_edge_clearance=0.3,
    )
    pro["net_settings"]["classes"] = [
        {"name": "Default", "clearance": 0.15, "track_width": 0.20, "via_diameter": 0.40, "via_drill": 0.20}
    ]
    (dest / "talk.kicad_pro").write_text(json.dumps(pro, indent=2) + "\n")
    (dest / "fp-lib-table").write_text(
        '(fp_lib_table (version 7) (lib (name "Talk")(type "KiCad")(uri "${KIPRJMOD}/Talk.pretty")(options "")(descr "whale-talkie N20")))\n'
    )


@mcp.tool()
def build_talk(output: str, route_file: str) -> dict:
    """Load the linked component set and explicit routes into a new two-layer board."""
    directory = Path(output).resolve()
    # Require a real exported, annotated sheet. Never synthesize unnamed PCB nets.
    import xml.etree.ElementTree as ET

    sheet = ET.parse(directory / "nets.xml")
    nodes = {}
    for net in sheet.findall(".//nets/net"):
        for pad in net.findall("node"):
            ref = pad.get("ref") + "." + pad.get("pin")
            assert ref not in nodes
            nodes[ref] = (net.get("name"), pad.get("pintype"), pad.get("pinfunction", ""))
    assert {r: ("" if n.startswith("unconnected-") else n) for r, (n, *_) in nodes.items()} == contract()
    assert not (directory / "talk.kicad_pcb").exists()
    project(directory)
    path = directory / "talk.kicad_pcb"
    lib = directory / "Talk.pretty"
    lib.mkdir()
    io = k.PCB_IO_KICAD_SEXPR()
    b = mark(k.BOARD(), "board")
    b.SetCopperLayerCount(2)
    parts = setup()
    ports = contract()
    nets = {}
    for net in sorted({a[0] for a in nodes.values()}):
        nets[net] = k.NETINFO_ITEM(b, net)
        b.Add(nets[net])
    for ref, part in parts.items():
        name = part["package"]
        if not (lib / (name + ".kicad_mod")).exists():
            io.FootprintSave(str(lib), package(b, part))
        fp = mark(io.FootprintLoad(str(lib), name), ref)
        b.Add(fp)
        fp.SetFPIDAsString("Talk:" + name)
        pathid = k.KIID_PATH()
        for label in ("sheet", ref):
            pathid.push_back(k.KIID(ident(label)))
        fp.SetPath(pathid)
        fp.SetSheetname("/")
        fp.SetSheetfile("talk.kicad_sch")
        fp.SetReference(ref)
        fp.SetValue(part["value"])
        fp.SetPosition(xy(*part["xy"]))
        if part["side"] == "B":
            fp.Flip(fp.GetPosition(), k.FLIP_DIRECTION_TOP_BOTTOM)
        fp.SetOrientationDegrees(part["angle"])
        if part["fit"] != "SMT":
            fp.SetAttributes(
                fp.GetAttributes()
                | (k.FP_EXCLUDE_FROM_BOM if part["fit"] != "HAND" else 0)
                | k.FP_EXCLUDE_FROM_POS_FILES
            )
            fp.SetDNP(part["fit"] == "DNP")
        for key, txt in [("Population", part["fit"]), ("JLCPCB", part["code"]), ("MPN", part["mpn"])]:
            fp.SetField(key, txt)
            fp.GetField(key).SetVisible(False)
        for i, field in enumerate(fp.GetFields()):
            mark(field, f"{ref}/field/{i}")
        drawings = fp.GraphicalItems()
        for i in range(drawings.size()):
            mark(drawings[i], f"{ref}/draw/{i}")
        for i, pad in enumerate(fp.Pads()):
            mark(pad, f"{ref}/pad/{i}")
            if pad.GetNumber():
                net, kind, pin = nodes[ref + "." + pad.GetNumber()]
                assert (net if not net.startswith("unconnected-") else "-") == part["nets"][
                    int(pad.GetNumber()) - first_pin(ref)
                ]
                pad.SetNet(nets[net])
                pad.SetPinFunction(pin)
                pad.SetPinType(kind)
                if ref == "RT1" and pad.GetNumber() == "2":
                    # Keep the hand-soldered return from sinking heat into the full pour.
                    pad.SetLocalZoneConnection(k.ZONE_CONNECTION_THERMAL)
        for j, z in enumerate(fp.Zones()):
            mark(z, ref + "/zone/" + str(j))
    # The common H1–H3 footprint uses one true unplated drill per instance.
    name = "M3_Clearance_3.4"
    h = k.FOOTPRINT(b)
    h.SetFPIDAsString("Talk:" + name)
    h.SetReference("H1")
    h.SetValue(name)
    h.SetAttributes(k.FP_BOARD_ONLY | k.FP_EXCLUDE_FROM_BOM | k.FP_EXCLUDE_FROM_POS_FILES)
    for field in h.GetFields():
        field.SetVisible(False)
    hole = k.PAD(h)
    hole.SetNumber("")
    hole.SetAttribute(k.PAD_ATTRIB_NPTH)
    hole.SetShape(k.PAD_SHAPE_CIRCLE)
    hole.SetDrillShape(k.PAD_DRILL_SHAPE_CIRCLE)
    hole.SetLocalClearance(MM(1.65))
    hole.SetSize(point(3.4, 3.4))
    hole.SetDrillSize(point(3.4, 3.4))
    hole.SetLayerSet(k.PAD.UnplatedHoleMask())
    h.Add(hole)
    for layer in (k.F_CrtYd, k.B_CrtYd):
        circle = k.PCB_SHAPE(h, k.SHAPE_T_CIRCLE)
        circle.SetLayer(layer)
        circle.SetCenter(point(0, 0))
        circle.SetEnd(point(3.35, 0))
        circle.SetWidth(MM(0.05))
        h.Add(circle)
    io.FootprintSave(str(lib), h)
    mounts = {
        ref: pose[:2]
        for ref, pose in json.loads((HERE / "placement.json").read_text()).items()
        if ref.startswith("H")
    }
    for ref, seat in mounts.items():
        h = mark(io.FootprintLoad(str(lib), name), ref)
        b.Add(h)
        h.SetFPIDAsString("Talk:" + name)
        h.SetReference(ref)
        h.SetValue(name)
        h.SetPosition(xy(*seat))
        h.SetLocked(True)
        for i, field in enumerate(h.GetFields()):
            mark(field, ref + "/field/" + str(i))
        for i, pad in enumerate(h.Pads()):
            mark(pad, ref + "/pad/" + str(i))
        shapes = h.GraphicalItems()
        for i in range(shapes.size()):
            mark(shapes[i], ref + "/draw/" + str(i))
    corners = [(0, 0), (W, 0), (W, H), (0, H)]

    # The wire relief is part of the outside profile. The cord slot is a separate loop.
    def cut(tag, a, c, mid=None):
        obj = mark(k.PCB_SHAPE(b, k.SHAPE_T_ARC if mid else k.SHAPE_T_SEGMENT), tag)
        obj.SetLayer(k.Edge_Cuts)
        obj.SetWidth(MM(0.05))
        if mid:
            obj.SetArcGeometry(xy(*a), xy(*mid), xy(*c))
        else:
            obj.SetStart(xy(*a))
            obj.SetEnd(xy(*c))
        b.Add(obj)

    # R1 lips: their centres are 28 mm from the datum and 3.6 from the
    # R2.6 scallop centre. Use the same exact endpoints on adjoining arcs.
    origin, relief = complex(32, 32), complex(3.03, 30.76)
    dist = abs(relief - origin)
    radial = (relief - origin) / dist
    along = (28**2 + dist**2 - 3.6**2) / (2 * dist)
    across = math.sqrt(28**2 - along**2)

    def lip(sign):
        fillet = origin + radial * complex(along, sign * across)
        outside = (fillet - origin) / 28
        inside = (relief - fillet) / 3.6
        bisector = (outside + inside) / abs(outside + inside)
        return fillet + outside, fillet + bisector, fillet + inside

    def arc(name, a, mid, end):
        def pt(z):
            return round(z.real, 6), round(z.imag, 6)

        cut(name, pt(a), pt(end), pt(mid))

    up, u_mid, u_root = lip(1)
    down, d_mid, d_root = lip(-1)
    arc("rim-top", complex(61, 32), complex(32, 3), up)
    arc("wire-top", up, u_mid, u_root)
    arc("wire-root", u_root, relief - 2.6 * radial, d_root)
    arc("wire-bottom", d_root, d_mid, down)
    arc("rim-bottom", down, complex(32, 61), complex(61, 32))
    cut("slot-n", (30.4, 5.2), (33.6, 5.2))
    cut("slot-e", (33.6, 5.2), (33.6, 9.4), (35.7, 7.3))
    cut("slot-s", (33.6, 9.4), (30.4, 9.4))
    cut("slot-w", (30.4, 9.4), (30.4, 5.2), (28.3, 7.3))
    pos = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            x, y = k.ToMM(p.GetPosition())
            pos[f.GetReference() + "." + p.GetNumber()] = [round(x - 100, 5), round(y - 50, 5)]
    (directory / "pads.json").write_text(json.dumps(pos, indent=1))
    if route_file:
        from routes import route

        tracks, vias = route(pos, contract())
        for i, (net, side, w, a, c) in enumerate(tracks):
            t = mark(k.PCB_TRACK(b), f"line{i}")
            t.SetNet(nets[net])
            t.SetLayer(F if side == "F" else B)
            t.SetWidth(MM(w))
            t.SetStart(xy(*a))
            t.SetEnd(xy(*c))
            b.Add(t)
        for i, (net, x, y) in enumerate(vias):
            v = mark(k.PCB_VIA(b), f"via{i}")
            v.SetNet(nets[net])
            v.SetPosition(xy(x, y))
            v.SetViaType(k.VIATYPE_THROUGH)
            v.SetLayerPair(F, B)
            v.SetDrill(MM(0.20))
            v.SetWidth(MM(0.45))
            v.SetFrontTentingMode(k.TENTING_MODE_TENTED)
            v.SetBackTentingMode(k.TENTING_MODE_TENTED)
            b.Add(v)

        def area(layer, label, points, block=False):
            z = mark(k.ZONE(b), label + str(layer))
            z.SetLayer(layer)
            z.SetZoneName(label)
            if block == "assembly":
                z.SetIsRuleArea(True)
                z.SetDoNotAllowFootprints(True)
                z.SetDoNotAllowPads(False)
                z.SetDoNotAllowTracks(False)
                z.SetDoNotAllowZoneFills(False)
                z.SetDoNotAllowVias(False)
            elif block:
                z.SetIsRuleArea(True)
                z.SetDoNotAllowZoneFills(True)
                z.SetDoNotAllowPads(block == "all" and label not in mounts)
                z.SetDoNotAllowFootprints(False)
                z.SetDoNotAllowTracks(block == "all")
                z.SetDoNotAllowVias(True)
            else:
                z.SetNet(nets[label])
                z.SetLocalClearance(MM(0.15))
                z.SetMinThickness(MM(0.12))
                z.SetPadConnection(k.ZONE_CONNECTION_FULL)
                z.SetThermalReliefGap(MM(0.20))
                z.SetThermalReliefSpokeWidth(MM(0.20))
                z.SetIslandRemovalMode(k.ISLAND_REMOVAL_MODE_ALWAYS)
            polygon = k.SHAPE_LINE_CHAIN()
            for x, y in points:
                polygon.Append(xy(x, y))
            polygon.SetClosed(True)
            z.AddPolygon(polygon)
            b.Add(z)

        area(B, "GND", corners)
        area(F, "GND", corners)

        def ring(x, y, r, dx=0):
            for i in range(128):
                a = 2 * math.pi * (i + 0.5) / 128
                yield (x + math.copysign(dx, math.cos(a)) + r * math.cos(a), y + r * math.sin(a))

        for layer in (F, B):
            for label, (x, y) in mounts.items():
                area(layer, label, list(ring(x, y, 3.36)), block="all")
            area(
                layer,
                "cord",
                # Clip only into H1’s overlapping 3.36 mm keepout, away from the unplated bore.
                [(min(x, 37.35) if 6.7 < y < 10.9 else x, y) for x, y in ring(32, 7.3, 4.61, 1.6)],
                block="all",
            )
            area(layer, "antenna", [(51.65, 22.75), (64, 22.75), (64, 41.25), (51.65, 41.25)], block="all")
        # Front-only assembly: forbid footprint courtyards in the 2 mm rim.
        # Keep the interface windows fixed in board space. A misplaced part
        # must not drag its exception around the perimeter with it.
        import shapely as s

        from shapely.affinity import rotate

        center = s.Point(32, 32)
        band = center.buffer(29.01, 256) - center.buffer(26.997, 256)
        # Follow the relief with the same 2 mm component setback as the rim.
        band |= s.Point(3.03, 30.76).buffer(4.603, 256) & center.buffer(29.01, 256)
        # Fixed exception in the covered left edge, clipped to the J2 approach.
        band -= s.box(6.15, 26, 8, 35.52)
        # Windows are specified in a bottom tangent frame, then swung into place.
        for angle, offset, half_width in [(-30, 0, 5.35), (0, 0, 6.25), (30, 0, 5.10)]:
            x = 32 + offset
            band -= rotate(s.box(x - half_width, 55, x + half_width, 65), -angle, origin=(32, 32))
        # Hardware may enter the assembly border; no electrical footprints may follow.
        for x, y in mounts.values():
            band -= s.Point(x, y).buffer(3.42, 128)
        strips = sorted(s.get_parts(band), key=lambda g: g.bounds)
        assert len(strips) == 3
        for j, g in enumerate(strips):
            assert not g.interiors
            area(F, "rim-2mm-" + str(j), list(g.simplify(0.001).exterior.coords)[:-1], block="assembly")
    # Projected head footprints and thumb cap are inspection geometry only.
    # They are neither milling contours nor printed rings.
    for key, (x, y) in {**mounts, "cap": (32, 32)}.items():
        guide = mark(k.PCB_SHAPE(b, k.SHAPE_T_CIRCLE), "mechanical/" + key)
        guide.SetLayer(k.Dwgs_User)
        guide.SetCenter(xy(x, y))
        guide.SetEnd(xy(x + (10 if key == "cap" else 2.85), y))
        guide.SetWidth(MM(0.16))
        b.Add(guide)
    if route_file in ("routed", "lettering"):
        from silk import apply

        apply(b, k, xy, point, mark, MM)
    if route_file == "routed":
        from artwork import add as add_art

        add_art(b, k, xy, mark)
    assert k.SaveBoard(str(path), b, True)
    return {"footprints": len(parts), "ports": len(ports), "nets": len(nets)}


if __name__ == "__main__":
    res = asyncio.run(
        mcp.call_tool(
            "build_talk", {"output": sys.argv[1], "route_file": sys.argv[2] if len(sys.argv) > 2 else ""}
        )
    )
    assert not res.is_error, res.content
    print(res.structured_content)
