"""Inspect actual ink, including tented bores that KiCad DRC can miss."""

from pathlib import Path
import json, sys, math
from verify import *
from shapely import affinity
from silk import entries, FRONT, MAP, DOTS, STROKES


def audit(d, strict=True):
    b = k.LoadBoard(str(d / "talk.kicad_pcb"))
    a = b.Drawings()
    texts = []
    for i in range(a.size()):
        if a[i].Type() != k.PCB_TEXT_T:
            continue
        t = k.Cast_to_PCB_TEXT(a[i])
        rear = t.GetLayer() == k.B_SilkS
        assert t.IsMirrored() == rear
        assert (t.GetTextWidth(), t.GetTextHeight(), t.GetTextThickness()) == (1000000, 1160000, 150000)
        assert not t.GetFontName() and not t.IsBold() and not t.IsItalic()
        x, y = k.ToMM(t.GetPosition())
        texts.append(
            (
                "B" if rear else "F",
                t.GetText(),
                round(x - 100, 5),
                round(y - 50, 5),
                round(t.GetTextAngle().AsDegrees(), 5),
            )
        )
    assert len(texts) == len(list(entries()))
    for native, source in zip(sorted(texts), sorted(entries())):
        assert native[:2] == source[:2] and math.dist(native[2:], source[2:]) < 0.00003, (native, source)
    assert ((set(MAP) - {"DNP"}) | set(MOUNTS)) == {f.GetReference() for f in b.GetFootprints()}
    holes0 = list(holes(d, "PTH")) + list(holes(d, "NPTH"))
    drills = s.union_all([s.Point(x, y).buffer(r, 32) for x, y, r in holes0])
    profile = geometry()[-1]
    # Compare legend order against actual routed pad nets, not the drawing proxy.
    coords = FRONT
    assert "revision N20" in coords and not {"whale", "talkie", "N20"} & coords.keys()

    def pad_info(ref, no):
        f = b.FindFootprintByReference(ref)
        assert not f.IsFlipped()
        p = next(a for a in f.Pads() if a.GetNumber() == str(no))
        x, y = k.ToMM(p.GetPosition())
        return round(x - 100, 5), round(y - 50, 5), p.GetNetname()

    for i, l, n in [
        (1, "TX", "TX0"),
        (2, "RX", "RX0"),
        (3, "GND", "GND"),
        (4, "3V3", "V33"),
        (5, "IO0", "BOOT"),
        (6, "EN", "EN"),
    ]:
        x, y, net = pad_info("TP" + str(i), 1)
        assert (
            net == n
            and abs(coords[l][0] - x) <= 0.41
            and ((coords[l][1] > y) if i in (1, 5) else (coords[l][1] < y))
        )
        assert min(range(1, 7), key=lambda j: math.dist(coords[l][:2], pad_info("TP" + str(j), 1)[:2])) == i
    assert not (set(coords) & {"S+", "S-"})
    assert pad_info("J3", 2)[-1] == "GND" and pad_info("J3", 3)[-1] == "TIP"
    assert math.dist(coords["NTC"][:2], pad_info("RT1", 2)[:2]) < 4
    sx, sy, _ = pad_info("SW2", 2)
    assert coords["ON"][0] < sx < coords["OFF"][0]
    assert [pad_info("SW2", i)[-1] for i in (1, 2, 3)] == ["SYS", "RUN", "GND"]
    assert coords["+"][1] > pad_info("J2", 2)[1] > pad_info("J2", 1)[1] > coords["-"][1]
    assert [pad_info("J2", i)[-1] for i in (1, 2)] == ["GND", "BAT"]
    assert b.FindFootprintByReference("R17").IsDNP() and any(
        f == "B" and n == "DNP" and math.dist((x, y), MAP["R17"]) < 1.8 for f, n, x, y, h in entries()
    )
    stats = {}
    pads = json.loads((d / "pads.json").read_text())
    bodies = []
    for n, p in setup().items():
        if p["fit"] != "SMT":
            continue
        x, y = p["xy"]
        w, h = {
            "U1": (13.2, 19),
            "U2": (2.2, 2),
            "U3": (1.7, 3.1),
            "U4": (3.1, 3.1),
            "U5": (4, 4),
            "U6": (1.7, 3.1),
            "U7": (1.7, 3.1),
            "Q1": (1.35, 2.2),
            "J3": (12, 6.4),
            "U8": (3, 3),
            "RN1": (1, 1),
            "RN2": (1, 2),
            "RN3": (1.6, 3.2),
            **{f"D{i}": (1.7, 1.25) for i in range(4, 7)},
            **{f"D{i}": (1.7, 1.25) for i in range(4, 7)},
            "J1": (8.94, 6.9),
            "J2": (7.59, 8.0),
            "U9": (3.9, 4.9),
            "U10": (1.25, 2.1),
            "MK2": (3, 4),
            "D7": (1.6, 0.8),
            "Q3": (1.7, 0.8),
            "MK1": (3, 4),
            "SW1": (6, 6.3),
            "SW2": (9, 3.6),
            "D1": (1.6, 1.6),
            "D2": (1.6, 1.2),
            "D3": (1.6, 1.2),
        }.get(n, {"C1206": (3.2, 1.6), "C0805": (2, 1.25)}.get(p["package"], (1.6, 0.8)))
        if n == "J2":
            x -= 0.6
            w, h = h, w
        bodies.append(affinity.rotate(s.box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), -p["angle"]))
    for side in "FB":
        layer = side + "_Silkscreen"
        ink = copper(d, layer)
        mask = copper(d, side + "_Mask")
        if side == "B":
            from artwork import check

            letters, paths, art = check(d)
            (d / "artwork.json").write_text(json.dumps(art, indent=2) + "\n")
        else:
            letters, paths = ink, primitives(d, layer)
        glyphs = list(s.get_parts(letters))
        widths = [p.width for p in paths]
        assert min(widths) >= 0.149999
        expected = (
            sum(len(t.replace(" ", "")) + t.count("i") for f, t, *_ in texts if f == side)
            + (len(DOTS) if side == "F" else 0)
            + sum(f == side for f, *_ in STROKES)
        )
        distances = []
        tree = s.STRtree(glyphs)
        for i, g in enumerate(glyphs):
            for j in tree.query(g.buffer(1), predicate="intersects"):
                if i < j:
                    distances.append(
                        (round(g.distance(glyphs[j]), 4), tuple(round(z, 2) for z in g.bounds[:2]))
                    )
        metrics = dict(
            glyphs_and_marks=len(glyphs),
            expected=expected,
            min_ink_gap_mm=min(distances)[0],
            min_stroke_mm=min(widths),
            min_edge_mm=round(ink.distance(profile.boundary), 4),
            min_mask_mm=round(mask.distance(ink), 4),
            min_drill_mm=round(ink.distance(drills), 4),
        )
        if side == "F":
            metrics["nominal_body_gap_mm"] = round(min(ink.distance(g) for g in bodies), 4)
        assert all(s.Point(q).distance(ink) > 3.35 for q in MOUNTS.values())
        if not strict:
            print(side, metrics, "closest", sorted(distances)[:4])
            print(
                "near bores",
                [
                    (round(x, 2), round(y, 2), round(ink.distance(s.Point(x, y)) - r, 3))
                    for x, y, r in holes0
                    if ink.distance(s.Point(x, y)) - r < 0.141
                ],
            )
            print(
                "near mask",
                [
                    (tuple(round(v, 2) for v in g.bounds[:2]), round(g.distance(mask), 4))
                    for g in glyphs
                    if g.distance(mask) < 0.14
                ],
            )
            continue
        assert (
            len(glyphs) == expected and metrics["min_ink_gap_mm"] >= 0.12 and metrics["min_edge_mm"] >= 0.3
        ), metrics
        assert (
            metrics["min_drill_mm"] >= 0.12
            and metrics["min_mask_mm"] >= 0.12
            and metrics.get("nominal_body_gap_mm", 1) > 0.1
        ), metrics
        if side == "F":
            for n, p in DOTS.items():
                assert ink.contains(s.Point(*p))
                closest = min((math.dist(v, p), k1) for k1, v in pads.items() if k1.startswith(n + "."))[1]
                assert closest == n + (".2" if n == "J3" else ".1"), (n, closest)
        stats[side] = metrics
    return stats


if __name__ == "__main__":
    d = Path(sys.argv[1])
    result = audit(d, len(sys.argv) == 2)
    if result:
        (d / "legend.json").write_text(json.dumps(result, indent=2) + "\n")
