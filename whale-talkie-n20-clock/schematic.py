"""Annotated terminal schematic, written by KiUtils via a process-local MCP tool."""

from copy import deepcopy

import kiutils.schematic as s
import kiutils.symbol as t
from kiutils.items.common import Justify

from circuit import Path, ident, setup, contract, first_pin
from kicad_mcp.server import mcp
import asyncio, sys

P = s.Position


def style(sz=1.1, h=False, side=None):
    return s.Effects(font=t.Font(height=sz, width=sz), hide=h, justify=Justify(horizontally=side))


def props(x, y, r, v, p, code):
    return [
        s.Property(k, w, i, P(x, y + i * 2.54, 0), style(1.27 if not i else 1.05, i > 1))
        for i, (k, w) in enumerate(
            [("Reference", r), ("Value", v), ("Footprint", p), ("Datasheet", ""), ("JLCPCB", code)]
        )
    ]


functions = {r: " ".join(d["pins"]) for r, d in setup().items() if d["pins"]}
shorts = {"SW1": "PTT  /  NO", "R17": "DO NOT FIT", "SW2": "RIM / SPDT", "J1": "5 V ONLY"}


def pin_type(r, i, n):
    if n == "-":
        return "passive"
    if (r, i) in {("U2", 1), ("U3", 5), ("U6", 5), ("J1", 2), ("J2", 1), ("J2", 2)}:
        return "power_out"
    if r in ("U1", "U2", "U3", "U4", "U5", "U8", "U6", "U7", "MK1", "MK2", "U9", "U10") and n in (
        "SYS",
        "V18",
        "V33",
        "GND",
        "VBUS",
        "BAT",
    ):
        return "power_in"
    if r in ("U5", "U8", "U1") and n in ("SDA", "SCL"):
        return "bidirectional"
    if r == "U8":
        return "input" if i in (5, 7) else "passive"
    if r == "U5":
        if i in (8, 10):
            return "passive"
        return "output" if i in (11, 12, 13, 15, 20, 21) else "input"
    if r == "U7":
        return "output" if i in (1, 7) else "input"
    if r == "U4":
        return "tri_state" if i in (3, 6) else "input"
    if r == "U9":
        return "output" if i in (2, 3) else "bidirectional" if i == 6 else "input"
    if r == "U10":
        return "output" if i == 4 else "input"
    if r in ("MK1", "MK2"):
        return "tri_state" if i == 4 else "input"
    if r == "U1":
        return (
            "output"
            if n
            in (
                "CONT",
                "BOOT",
                "AMP_EN",
                "RAW_CLK",
                "RED",
                "GREEN",
                "BLUE",
                "TX0",
                "AUDIO_DIN",
                "BCLK",
                "LRCLK",
            )
            else "input"
        )
    if r == "U3" or (r == "U2" and i == 4):
        return "input"
    return "passive"


@mcp.tool()
def talk_diagram(directory: str) -> dict:
    """Use checked terminal intent, not PCB tracks, to create the annotated circuit."""
    d = Path(directory)
    data = setup()
    want = contract()
    g = s.Schematic.create_new()
    g.uuid = ident("sheet")
    g.version = "20230121"
    g.paper.paperSize = "A1"
    g.titleBlock = s.TitleBlock(
        title="whale-talkie  /  Bluetooth PTT", revision="N20", company="round 58 mm   |   front assembly"
    )
    library = t.SymbolLib()
    seen = set()

    def note(x, y, text, size=1.45):
        g.texts.append(s.Text(text, P(x, y, 0), style(size, False, "left"), ident("title" + text)))

    def component(r, x, y):
        assert r not in seen
        seen.add(r)
        p = data[r]
        mpn = p["value"]
        package = "Talk:" + p["package"]
        smt = p["fit"] in ("SMT", "HAND")
        nets = [want[f"{r}.{i + first_pin(r)}"] or "-" for i in range(len(p["nets"]))]
        n = len(nets)
        rows = (n + 1) // 2
        pin_names = functions[r].split() if r in functions else ["~"] * n
        assert n == len(pin_names)
        x, y = [round(round(z / 1.27) * 1.27, 4) for z in (x, y)]
        body = (17.78 if r == "U1" else 13.97 if n > 4 else 8.89) if r in functions else 5.08
        top = y - (rows - 1) * 1.27
        hei = rows * 1.27 + 1.27
        ref = "".join(c for c in r if not c.isdigit())
        sid = "S_" + r
        prop = props(0, hei + 5.08, ref, mpn, package, p["code"])
        prop[1].position.Y = hei + 2.54
        symbol = t.Symbol(
            libraryNickname="Talk",
            entryName=sid,
            pinNames=True,
            pinNamesOffset=0.7,
            inBom=smt,
            onBoard=True,
            properties=prop,
        )
        unit = t.Symbol(entryName=sid, unitId=1, styleId=1)
        unit.graphicItems.append(
            t.SyRect(
                start=P(-body, hei),
                end=P(body, -hei),
                stroke=t.Stroke(0.254, "default"),
                fill=t.Fill("background"),
            )
        )
        symbol.units = [unit]
        g.libSymbols.append(symbol)
        local = deepcopy(symbol)
        local.libraryNickname = None
        library.symbols.append(local)
        ins = s.SchematicSymbol(
            libraryNickname="Talk",
            entryName=sid,
            position=P(x, y, 0),
            unit=1,
            uuid=ident(r),
            onBoard=True,
            inBom=smt,
            dnp=p["fit"] == "DNP",
            properties=props(x, y - hei - 5.08, r, mpn, package, p["code"]),
        )
        ins.instances = [s.SymbolProjectInstance("talk", [s.SymbolProjectPath("/" + g.uuid, r, 1)])]
        g.schematicSymbols.append(ins)
        if r in shorts:
            note(x - 3, y + hei + 2.7, shorts[r], 1.13)
        for j, net in enumerate(nets):
            left = j < rows
            direction = -1 if left else 1
            index = j if left else n - 1 - j
            u = direction * (body + 3.81)
            v = round(top + index * 2.54, 4)
            origin = P(round(x + u, 4), v)
            end = P(round(x + u + direction * 3.81, 4), v)
            key = f"{r}.{j + first_pin(r)}"
            ins.pins[str(j + first_pin(r))] = ident(key)
            unit.pins.append(
                t.SymbolPin(
                    pin_type(r, j + first_pin(r), net),
                    "line",
                    P(u, round(y - v, 4), 0 if left else 180),
                    3.81,
                    pin_names[j],
                    style(1.03),
                    str(j + first_pin(r)),
                    style(0.92),
                )
            )
            if net == "-":
                g.noConnects.append(s.NoConnect(origin, ident("NC" + key)))
                continue
            g.graphicalItems.append(
                s.Connection("wire", [origin, end], s.Stroke(0, "default"), ident("W" + key))
            )
            end2 = P(end.X, end.Y, 180 if left else 0)
            g.globalLabels.append(
                s.GlobalLabel(
                    net,
                    "passive",
                    False,
                    end2,
                    style(0.98, False, "right" if left else "left"),
                    ident("L" + key),
                )
            )

    note(23, 22, "whale-talkie   /   N20      Bluetooth dictation fob     •     prototype", 3.1)
    note(23, 33, "01    Bluetooth Classic radio, boot and fixture", 2.05)
    component("U1", 68, 80)

    def grid(refs, x, y, cols, dx=68, dy=23):
        for i, r in enumerate(refs.split()):
            component(r, x + i % cols * dx, y + i // cols * dy)

    grid("C1 C2 R1 C3 R2", 149, 57, 3, 61, 31)
    note(133, 107, "GPIO36: poll key. GPIO34: PDM input. GPIO32: clock.", 1.43)
    note(133, 114, "TP4: reference only. Do not backfeed the LDO.", 1.43)
    grid("TP1 TP2 TP3 TP4 TP5 TP6", 350, 57, 3, 84, 31)
    note(324, 107, "3.3 V serial. BOOT = MCLK at runtime. Release TP5 after ROM entry.", 1.43)
    note(23, 134, "02    Dual PDM   /   orange optical veto   /   separate RGB status", 2.05)
    grid("SW1 R8 U4 C4 MK1 C5 MK2 C35", 55, 157, 8, 71, 28)
    grid("R3 R4 R7 R6 R5 D1 R9 RN1", 52, 181, 9, 62, 26)
    grid("U9 C36 TP7 U10 C37 D7 Q3", 62, 205, 7, 80, 28)
    grid("R38 R39 R40 R41 R42", 52, 230, 5, 61, 26)
    note(353, 225, "CONT (IO23) or PTT: request only. TP7 programs U9.", 1.55)
    note(353, 233, "U10 passes QUAL only while Q3 sees light. Keep D1 optically isolated.", 1.55)
    note(
        23, 248, "03    Power path   /   single protected 4.2 V LiPo   /   charging inhibited as built", 2.05
    )
    grid("J1 D2 D3 U2 J2 RT1", 61, 274, 6, 93, 30)
    grid("RN2 C8 C6 C7 R14 R15 R16 R17", 50, 303, 9, 61, 26)
    grid("SW2 U3 C9 C10", 61, 335, 4, 78, 30)
    note(
        23,
        354,
        "SW2 bottom right. Face up: left ON, right OFF. Switches regulator enable only.",
        1.45,
    )
    note(350, 329, "Keep R17 open. Qualify cell, NTC, USB and thermals first.", 1.5)
    note(350, 337, "J2: plug from left. Lower + (2), upper GND (1). Meter pack.", 1.5)
    note(
        23,
        364,
        "Values are nominal. NC crosses are intentional. Use BOM.csv for manufacturers, part numbers and population.",
        1.65,
    )
    note(23, 381, "04    WM8904   /   stereo headphones   /   GPIO0 MCLK   /   no mic or line input", 2.05)
    component("U5", 68, 427)
    grid("C11 C12 C13 C14 C15 C16 C17 C18 C19 C20 C21 C22 U6 C27 C28 RN3 R43 R44", 160, 406, 7, 62, 23)
    note(
        23,
        476,
        "05    TRRS output only   /   3-4 closed empty   /   2 and 5 grounded, no mic bias",
        2.05,
    )
    grid("J3 R21 R22 R23 R24 D4 D5 D6", 61, 501, 6, 93, 26)
    note(615, 285, "07    Independent stereo disconnect", 2.05)
    component("U8", 692, 325)
    note(615, 412, "Arrays: outer pairs 1-8 and 4-5 only. RGB: 1-4 and 2-3.")
    grid("C34 R37", 651, 375, 2, 93, 32)
    note(615, 465, "GPIO4 low grounds the jack, not the codec. High connects L/R.")
    note(615, 33, "06    External temperature interlock", 2.05)
    grid("U7 Q1 R30 R31 R32 R33 R34 R35 R36 C30", 651, 62, 2, 93, 32)
    note(612, 218, "Both OK outputs required. Keep R17 open.")
    note(612, 229, "U2 TS fixed: only U7 senses the bead.")
    note(612, 240, "No single-fault or charging qualification.")
    note(
        23,
        554,
        "Fit only passive common-return headphones. Verify jack contacts before applying power. No onboard charge.",
    )
    assert set(data) == seen, set(data) ^ seen
    g.to_file(str(d / "talk.kicad_sch"))
    library.to_file(str(d / "Talk.kicad_sym"))
    (d / "sym-lib-table").write_text(
        '(sym_lib_table (version 7) (lib (name "Talk")(type "KiCad")(uri "${KIPRJMOD}/Talk.kicad_sym")(options "")(descr "Talk terminal symbols")))\n'
    )
    return {"symbols": len(seen), "labels": len(g.globalLabels)}


if __name__ == "__main__":
    res = asyncio.run(mcp.call_tool("talk_diagram", {"directory": sys.argv[1]}))
    assert not res.is_error, res.content
    print(res.structured_content)
