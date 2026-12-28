"""Board and off-board bill of materials. Use rim.py for mechanical checks."""

import csv, sys, collections
from pathlib import Path
from circuit import setup, FITTED

D = Path(sys.argv[1]).resolve()
model = setup()
companies = {
    "U1": "Espressif",
    "U2": "Texas Instruments",
    "U3": "Diodes Inc.",
    "U4": "Nexperia",
    "U5": "Cirrus Logic",
    **{f"C{i}": "Murata" for i in (16, 17, 18)},
    **{f"RN{i}": "UNI-ROYAL" for i in (1, 2, 3)},
    "U6": "Diodes Inc.",
    "U7": "Texas Instruments",
    "Q1": "Nexperia",
    "J3": "XKB Connection",
    **{f"D{i}": "Nexperia" for i in range(4, 7)},
    "U8": "Texas Instruments",
    "U9": "Microchip",
    "U10": "Texas Instruments",
    "R38": "UNI-ROYAL",
    "D7": "EKINGLUX",
    "Q3": "Everlight",
    "MK2": "MEMSensing",
    "MK1": "MEMSensing",
    "J1": "GCT",
    "J2": "XYECONN",
    "D1": "Kingbright",
    "D2": "Texas Instruments",
    "D3": "Texas Instruments",
    "RT1": "Vishay",
    "SW1": "Omron",
    "SW2": "C&K / Littelfuse",
}
groups = collections.defaultdict(list)
for r, p in model.items():
    if p["fit"] == "BARE":
        continue
    company = companies.get(r, "Samsung Electro-Mechanics" if r.startswith("C") else "Yageo")
    groups[p["fit"], company, p["mpn"], p["value"], p["package"], p["code"]].append(r)
with (D / "BOM.csv").open("w", newline="") as out:
    w = csv.writer(out)
    w.writerow(
        [
            "References",
            "Order qty / unit",
            "Install",
            "Manufacturer",
            "MPN",
            "Value",
            "Land pattern",
            "JLC hint only",
            "Purpose / qualification",
        ]
    )
    for key, refs in groups.items():
        fit, company, mpn, v, pkg, code = key
        w.writerow(
            [
                " ".join(refs),
                len(refs) if fit in FITTED else 0,
                fit,
                company,
                mpn,
                v,
                pkg,
                code,
                "; ".join(dict.fromkeys(model[r]["why"] for r in refs)),
            ]
        )
    w.writerow(
        [
            "BT1",
            1,
            "OFFBOARD",
            "Adafruit",
            "1578",
            "Protected 1S 3.7 V 500 mAh",
            "29 x 36 x 4.75 mm nominal; PH-2",
            "",
            "Meter before mating: J2.1 negative, J2.2 positive. Do not rely on plug keying.",
        ]
    )
    for r, v, n in [
        (
            "ME6",
            "M3 button head screw / ISO 7380-1, length TBD",
            "Rear entry; 5.7 mm head diameter x 1.65 high; candidate only, confirm length on the shell.",
        ),
        (
            "ME7",
            "Short M3 female insert / 4.6 mm OD x 4 mm",
            "Front shell only. Install before electronics; test the actual insert and plastic.",
        ),
        ("PCB1", "whale-talkie N20", "2-layer FR-4, 1.6 mm, red mask, white legend, ENIG, lead free"),
        (
            "ME1",
            "Grip with insulated cell tray and integral cord guide",
            "Split covers for 58 mm PCB; insulated wire saddle at left relief and separate cord guide. Not released",
        ),
        (
            "ME5",
            "Breakaway neck strap with soft doubled loop",
            "Fit through polymer guide only; nonmetallic tail. Prototype only.",
        ),
        (
            "ME2",
            "Guided thumb cap and light pipe",
            "20 mm dished cap over SW1, raised underside; central pusher, guide and stop required",
        ),
        (
            "ME3",
            "Dual gasket and mesh set",
            "Independent seals for MK1 and MK2. Check compression and vent alignment",
        ),
        (
            "ME8",
            "Isolated optical window",
            "Reflect D7 into Q3 at window. Reject sunlight and D1. Not released",
        ),
        (
            "ME4",
            "Cell restraint + NTC tape",
            "Nonconductive padding; no cell compression or unsupported button loading",
        ),
    ]:
        w.writerow(
            [
                r,
                3 if r in ("ME6", "ME7") else 1,
                "CUSTOM",
                "Build to drawing" if r == "PCB1" else "Concept / not released",
                "",
                v,
                "",
                "",
                n,
            ]
        )
with (D / "BOM.csv").open() as f:
    rows = list(csv.DictReader(f))
    seen = [r for row in rows if row["Install"] in FITTED for r in row["References"].split()]
    assert len(seen) == len(set(seen)) and set(seen) == {r for r, p in model.items() if p["fit"] in FITTED}
    for row in rows:
        if row["Install"] in FITTED:
            for r in row["References"].split():
                assert model[r]["mpn"] == row["MPN"]
