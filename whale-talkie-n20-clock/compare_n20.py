"""Check the N20 change set and two independent CAD builds against N19 art."""

import csv, hashlib, json, sys, xml.etree.ElementTree as et
from pathlib import Path
from collections import Counter


def pins(d):
    return Counter(
        (p.get("ref"), p.get("pin"), n.get("name"))
        for n in et.parse(d / "nets.xml").iter("net")
        for p in n.findall("node")
    )


def electrical(d):
    with (d / "BOM.csv").open() as h:
        return Counter(
            (
                ref,
                r["Install"],
                r["Manufacturer"],
                r["MPN"],
                r["Value"],
                r["Land pattern"],
                r["JLC hint only"],
            )
            for r in csv.DictReader(h)
            if r["Install"] != "CUSTOM"
            for ref in r["References"].split()
        )


def film(p):
    return [
        line
        for line in p.read_bytes().splitlines()
        if not any(k in line for k in [b"TF.CreationDate,", b"G04 Created by KiCad", b"; DRILL file KiCad"])
    ]


def compare(old, first, second):
    assert __debug__
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    assert sha(old / "talk.kicad_pcb") == "ab6554541082c5f7f6da59de164e4299a894c8427d7d3fd1f454ff6cdfbe03d6"
    removed = set("R10 R11 R12 R13 R18 R19 R20 C23 C24 C25 C26 C31 C32 C33".split())
    added = set("RN1 RN2 RN3 R43 R44".split())
    changed = {"U5", "U8", "R37", "C34"} | {f"C{n}" for n in range(11, 23)}

    def inventory(d):
        values = electrical(d)
        by_ref = {r: fields for r, *fields in values}
        assert len(by_ref) == values.total()
        return by_ref

    a, b = inventory(old), inventory(first)
    assert a.keys() - b.keys() == removed and b.keys() - a.keys() == added
    for r in a.keys() & b.keys() - changed:
        assert a[r] == b[r], r

    def unaffected(d):
        return Counter(
            (r, p, n)
            for r, p, n in pins(d).elements()
            if r not in removed | added | changed and not (r == "U1" and p == "12")
        )

    assert unaffected(old) == unaffected(first)

    def load(d, f):
        return json.loads((d / f).read_text())

    pa, pb = [load(d, "pads.json") for d in [old, first]]
    for k, pos in pa.items():
        if k.split(".")[0] not in removed | changed:
            assert pb[k] == pos, k
    assert film(old / "plots/talk-Edge_Cuts.gbr") == film(first / "plots/talk-Edge_Cuts.gbr")
    assert film(old / "plots/talk-NPTH.drl") == film(first / "plots/talk-NPTH.drl")
    assert sha(old / "talk.kicad_pro") == sha(first / "talk.kicad_pro")
    for d in (first, second):
        v = inventory(d)
        assert v["R17"][0] == "DNP" and v["RT1"][0] == "HAND"
        smt = [r for r in v if v[r][0] == "SMT"]
        mpns = Counter(v[r][2] for r in smt)
        assert len(smt) == 89 and len(mpns) == 42 and len({v[r][-1] for r in smt}) == 42
        with (d / "positions.csv").open() as file:
            assert Counter(row["Ref"] for row in csv.DictReader(file)) == Counter(smt)
        assert pins(d) == pins(first) and pins(d).total() == 374
        assert load(d, "artwork.json")["image_center_mm"] == load(old, "artwork.json")["image_center_mm"]
        erc = load(d, "erc.json")
        drc = load(d, "drc.json")
        assert not erc["ignored_checks"] and erc["sheets"] and not any(s["violations"] for s in erc["sheets"])
        assert not any(
            drc[k] for k in ["ignored_checks", "violations", "unconnected_items", "schematic_parity"]
        )
    for name in "talk.kicad_pcb talk.kicad_pro talk.kicad_sch Talk.kicad_sym pads.json BOM.csv positions.csv checks.json legend.json privacy.json radial.json rim.json wire-relief.json packing.json artwork.json".split():
        assert sha(first / name) == sha(second / name), name

    def films(d):
        return {p.name: film(p) for p in (d / "plots").iterdir() if p.suffix in (".gbr", ".drl")}

    assert len(films(first)) == 11 and films(first) == films(second)
    print(
        "N19 art → N20: ports, bores, outline, rules and unchanged pads matched. 89 placements, 42 SMT codes, 374 terminals; repeat CAD and 11 films/drills matched."
    )


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
