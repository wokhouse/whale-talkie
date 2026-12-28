"""Negative control: force four footprints across the rim on a temporary copy.
Expect DRC failures on that copy; the original must not change. Run with the
path to a rebuilt directory as the only argument. No modified board is kept.
"""

import sys, json, subprocess, tempfile
import pcbnew as k
from pathlib import Path

b = k.LoadBoard(str(Path(sys.argv[1]).resolve() / "talk.kicad_pcb"))
for ref, dx in [("C18", -9), ("RT1", -7), ("J2", -4.5), ("U1", 4.5)]:
    f = b.FindFootprintByReference(ref)
    pt = f.GetPosition()
    f.SetPosition(k.VECTOR2I(pt.x + k.FromMM(dx), pt.y))
with tempfile.TemporaryDirectory() as t:
    p = Path(t) / "rim-test.kicad_pcb"
    assert k.SaveBoard(str(p), b, True)
    subprocess.run(
        ["kicad-cli", "pcb", "drc", "--format", "json", "-o", "result.json", p.name], cwd=t, check=True
    )
    report = json.loads((p.parent / "result.json").read_text())
    hits = sorted(
        (x["description"], i["description"])
        for i in report["violations"]
        for x in i["items"]
        if i["type"] == "items_not_allowed" and "Footprint" in x["description"]
    )
    print(hits)
    assert {s for s, d in hits if "rim-2mm-" in d} == {
        "Footprint " + ref for ref in ("RT1", "C18", "J2", "U1")
    }
