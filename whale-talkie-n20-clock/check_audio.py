"""N20 acceptance contract against fresh KiCad XML, independent of placement code."""

from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def read(path):
    nets = {}
    for n in ET.parse(path / "nets.xml").findall("nets/net"):
        for x in n:
            k = x.get("ref") + "." + x.get("pin")
            assert k not in nets
            nets[k] = n.get("name")
    return nets


def check(nets):
    # WM8904, rev 4.1 QFN column, not Figure 71's CSP numbering.
    # TS5A22362DRCR top view: NO is codec, common is jack, NC is ground.
    wanted = {
        "U5": "- SCL SDA V33 GND V18 V18 CPCA GND CPCB CP_P CP_N HPL GND HPR - GND - V18 MBIAS VMID GND V18 - - - - BOOT BCLK LRCLK - AUDIO_DIN GND",
        "U8": "V33 HPL TIP GND AMP_EN GND AMP_EN GND RING HPR GND",
        "RN1": "K_G K_B BLUE GREEN",
        "RN2": "CC1 - - CC2 GND - - GND",
        "RN3": "SCL - - SDA V33 - - V33",
        "R37": "AMP_EN GND",
        "R43": "ZL GND",
        "R44": "ZR GND",
        "C11": "V33 GND",
        "C12": "V18 GND",
        "C13": "V18 GND",
        "C14": "V18 GND",
        "C15": "V18 GND",
        "C16": "CPCA CPCB",
        "C17": "CP_P GND",
        "C18": "CP_N GND",
        "C19": "VMID GND",
        "C20": "MBIAS GND",
        "C21": "HPL ZL",
        "C22": "HPR ZR",
        "C34": "V33 GND",
    }
    for r, row in wanted.items():
        for i, net in enumerate(row.split(), 1):
            k = f"{r}.{i}"
            v = nets.get(k, "")
            assert (
                v == net if net != "-" else v.startswith("unconnected-") and list(nets.values()).count(v) == 1
            ), (k, net, v)
    for n, ks in {
        "BOOT": "U1.21 R2.2 TP5.1 U5.28",
        "AMP_EN": "R37.1 U1.22 U8.5 U8.7",
        "TIP": "U8.3 J3.3 D4.1 R21.1",
        "RING": "U8.9 J3.6 D5.1 R24.1",
        "SCL": "U5.2 U1.16 RN3.1",
        "SDA": "U5.3 U1.18 RN3.4",
        "CC1": "J1.3 D2.3 RN2.1",
        "CC2": "J1.4 D3.3 RN2.4",
        "HPL": "U5.13 U8.2 C21.1",
        "HPR": "U5.15 U8.10 C22.1",
        "BCLK": "U5.29 U1.14",
        "LRCLK": "U5.30 U1.15",
        "AUDIO_DIN": "U5.32 U1.13",
    }.items():
        assert {k for k, v in nets.items() if v == n} == set(ks.split()), n
    assert nets["U1.12"].startswith("unconnected-") and "RESET_N" not in nets.values()
    for enable in (False, True):
        for channel, ctl, common, no, nc in [("TIP", 5, 3, 2, 4), ("RING", 7, 9, 10, 8)]:
            assert nets[f"U8.{ctl}"] == "AMP_EN" and nets[f"U8.{common}"] == channel
            assert nets[f"U8.{no if enable else nc}"] == (
                {"TIP": "HPL", "RING": "HPR"}[channel] if enable else "GND"
            )


def main(folder):
    nets = read(folder)
    check(nets)
    bad = [
        ("U5.13", "U5.15"),
        ("U8.2", "U8.4"),
        ("U8.5", "U8.6"),
        ("RN2.4", "RN2.8"),
        ("RN1.3", "RN1.4"),
        ("RN3.1", "RN3.4"),
        ("U5.9", "U5.8"),
        ("U5.2", "U5.3"),
        ("U5.14", "U5.16"),
    ]
    for a, b in bad:
        try:
            check({**nets, a: nets[b], b: nets[a]})
        except AssertionError:
            continue
        raise AssertionError((a, b))
    print("N20 static pin contract OK; both output states and", len(bad), "negative controls; no bench test")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
