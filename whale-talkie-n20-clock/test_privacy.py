"""Independent N20 signal contract. Check exact membership, not just named nets."""

from pathlib import Path
import json, math, sys, xml.etree.ElementTree as ET

pins = {
    "PTT_N": "U1.4 SW1.3 SW1.4 R8.2 U9.7",
    "CONT": "U1.31 U9.4 R39.1",
    "UPDI": "TP7.1 U9.6",
    "OPT_N": "Q3.1 U10.6 U9.5 R40.2",
    "QUAL": "U9.3 U10.1 R42.1",
    "MIC_OE_N": "U4.1 U4.7 R41.2 U10.4",
    "LAMP_A": "D7.1 R38.2",
    "LAMP_K": "D7.2 U9.2",
    "MIC_CLK": "R7.2 R6.1 MK1.3 MK2.3",
    "MIC_DATA": "U4.5 R5.1 MK1.4 MK2.4",
    "RAW_CLK": "U1.11 U4.2 R3.1",
    "RX_PDM": "U1.9 U4.3 R4.1",
    "CLK_DRV": "R7.1 U4.6",
    "RED": "U1.30 R9.2",
    "GREEN": "U1.32 RN1.4",
    "BLUE": "U1.34 RN1.3",
    "K_R": "R9.1 D1.2",
    "K_G": "RN1.1 D1.3",
    "K_B": "RN1.2 D1.4",
    "V33": "U10.5 C37.1 U4.8 U9.1 R38.1 R40.1 R41.1 C35.1 C36.1 MK1.1 MK2.1 MK2.2 D1.1 R8.1",
    "GND": "U10.2 U10.3 C37.2 U4.4 U9.8 Q3.2 R39.2 R42.2 C35.2 C36.2 MK1.2 R4.2 R5.2 R6.2 J3.2 J3.5 MK2.5 MK2.6 MK2.7 MK2.8",
}


def require(nets):
    for net, members in pins.items():
        expected = set(members.split())
        actual = {k for k, v in nets.items() if v == net}
        assert expected <= actual if net in ("V33", "GND") else actual == expected, (
            net,
            expected - actual,
            actual - expected,
        )


def check(d):
    pairs = [
        (p.get("ref") + "." + p.get("pin"), n.get("name"))
        for n in ET.parse(d / "nets.xml").iter("net")
        for p in n.findall("node")
    ]
    nets = dict(pairs)
    assert len(nets) == len(pairs)
    require(nets)
    for tag, wrong in [
        ("MK2.2", "GND"),
        ("D7.1", "GND"),
        ("U4.1", "PTT_N"),
        ("U4.7", "CONT"),
        ("U1.31", "QUAL"),
        ("Q3.2", "OPT_N"),
        ("U10.4", "OPT_N"),
        ("U9.5", "CONT"),
        ("TP7.1", "SDA"),
        ("U1.32", "LAMP_K"),
    ]:
        try:
            require({**nets, tag: wrong})
        except AssertionError:
            continue
        raise AssertionError(("missed fault", tag))
    # The same time-stamped stock table is reconciled to *all* placements.
    import csv

    with Path(__file__).with_name("stock.csv").open() as file:
        manifest = [r for r in csv.DictReader(file) if r["scope"] == "SMT"]
    with (d / "BOM.csv").open() as file:
        rows = [r for r in csv.DictReader(file) if r["Install"] == "SMT"]
    actual = {}
    for row in rows:
        refs = row["References"].split()
        assert len(refs) == int(row["Order qty / unit"])
        for ref in refs:
            assert ref not in actual
            actual[ref] = (row["MPN"], row["JLC hint only"])
    assert len(actual) == 89 and len(set(actual.values())) == len(manifest) == 42
    assert {(r["MPN"], r["JLCPCB"]) for r in manifest} == set(actual.values())
    for entry in manifest:
        unit = list(actual.values()).count((entry["MPN"], entry["JLCPCB"]))
        need = max(int(entry["leastPatchNumber"]), 12 * unit + int(entry["lossNumber"]))
        assert unit == int(entry["per_unit"]) and need == int(entry["screen_need"])
        assert int(entry["stockCount"]) >= max(100, need)
    pads = json.loads((d / "pads.json").read_text())
    for m, c in [("MK1", "C5"), ("MK2", "C35"), ("U9", "C36"), ("U10", "C37")]:
        assert math.dist(pads[m + (".5" if m == "U10" else ".1")], pads[c + ".1"]) < 3.4, (m, c)
    ports = [[round(x - 0.425, 4), round(y - 1.255, 4)] for x, y in (pads["MK1.1"], pads["MK2.1"])]
    assert math.dist(*ports) > 27 and math.dist(pads["D1.1"], pads["D7.1"]) > 12
    # TI SCES417M table 7-1, indexed by C,B,A. C=dark B=grant A=0.
    for dark in (0, 1):
        for grant in (0, 1):
            oe_n = (1, 1, 0, 0, 1, 0, 1, 0)[4 * dark + 2 * grant]
            assert (not oe_n) == (grant and not dark)
    print(
        json.dumps(
            dict(
                ports_mm=ports,
                spacing_mm=round(math.dist(*ports), 4),
                controlled_paths=["clock", "data"],
                negative_controls=10,
                optical_validation=False,
                microphone_tested=False,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]))
