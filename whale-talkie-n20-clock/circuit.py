"""TALK N20 • component contract. Millimetres from the N13 datum, front, Y down."""

from pathlib import Path
import uuid

HERE = Path(__file__).resolve().parent
# Virtual pour canvas only. N20 retains the N13 datum: Ø58, centre (32, 32).
W, H = (64, 64)
FITTED = ("SMT", "HAND")


def ident(label):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "whale-talkie-n20/" + label))


# Front view, mm from N13 datum. Rotation is KiCad degrees.
import json

PLACEMENT = {
    n: tuple(q) for n, q in json.loads((HERE / "placement.json").read_text()).items() if not n.startswith("H")
}


def setup():
    data = {}

    def add(r, mpn, pkg, nets, why, side="F", fit="SMT", pins="", val="", code=""):
        x, y, angle = PLACEMENT[r]
        assert r not in data
        data[r] = dict(
            value=val or mpn,
            mpn=mpn,
            package=pkg,
            xy=(x, y),
            angle=angle,
            side=side,
            fit=fit,
            nets=nets.split(),
            pins=pins.split(),
            why=why,
            code=code,
        )

    def R(i, v, nets, why, side="F", fit="SMT"):
        add(
            "R" + str(i),
            "RC0603FR-07" + v + "L" if v != "0R" else "RC0603JR-070RL",
            "R0603" if fit == "SMT" else "Link0603",
            nets,
            why,
            side,
            fit,
            val=v,
        )

    def C(i, v, nets, why, side="F"):
        part, pkg, code = {
            "100n": ("CL10B104KB8NNNC", "C0603", ""),
            "1u": ("CL10B105KA8NNNC", "C0603", "C29936"),
            "4u7": ("CL21A475KPFNNNE", "C0805", ""),
            "10u": ("CL21A106KAYNNNE", "C0805", "C15850"),
            "22u": ("CL31A226KPHNNNE", "C1206", ""),
        }[v]
        add("C" + str(i), part, pkg, nets, why, side, val=v, code=code)

    add(
        "U1",
        "ESP32-MINI-1-N4",
        "MINI1",
        "GND GND V33 PTT_N - - - EN RX_PDM JACK RAW_CLK - AUDIO_DIN BCLK LRCLK SCL - SDA - - BOOT AMP_EN - - - - GND - - RED CONT GREEN - BLUE RX0 TX0 - GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND",
        "Classic Bluetooth A2DP / HF / HID; 4 MB, integrated PCB antenna, no PSRAM",
        pins="GND GND V33 I36 I37 I38 I39 EN I34 I35 IO32 IO33 IO25 IO26 IO27 IO14 IO12 IO13 IO15 IO2 IO0 IO4 NC23 NC24 IO9 IO10 GND NC28 IO5 IO18 IO23 IO19 IO22 IO21 RXD0 TXD0 NC37 GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND GND EP",
    )
    C(1, "22u", "V33 GND", "radio reservoir")
    C(2, "100n", "V33 GND", "radio HF bypass")
    R(1, "10K", "V33 EN", "EN pull-up")
    C(3, "1u", "EN GND", "EN delay")
    R(2, "10K", "V33 BOOT", "flash strap; GPIO0 becomes MCLK after boot")
    for i, n in enumerate(["TX0", "RX0", "GND", "V33", "BOOT", "EN"], 1):
        add("TP" + str(i), "", "Probe", n, "3.3 V UART fixture / sense only", fit="BARE", val=n)
    add(
        "U4",
        "74LVC2G125DP,125",
        "SOT505",
        "MIC_OE_N RAW_CLK RX_PDM GND MIC_DATA CLK_DRV MIC_OE_N V33",
        "optical interlock gates both mic clock and return data; active-low OE on pins 1 and 7",
        pins="OE1_N A1 Y2 GND A2 Y1 OE2_N VCC",
    )
    add(
        "MK1",
        "MSM261DHT006",
        "MSM261DHT006",
        "V33 GND MIC_CLK MIC_DATA GND GND GND GND",
        "PDM top port; gasket to lid, not through PCB",
        pins="VDD LR CLOCK DATA GND5 GND6 GND7 GND8",
        code="C51928215",
    )
    # Internal microphones share only the gated side; channel strap is permanent.
    add(
        "MK2",
        "MSM261DHT006",
        "MSM261DHT006",
        "V33 V33 MIC_CLK MIC_DATA GND GND GND GND",
        "Second top port; complementary PDM half-cycle",
        pins="VDD LR CLOCK DATA GND5 GND6 GND7 GND8",
    )
    C(35, "100n", "V33 GND", "MK2 local bypass")
    add(
        "U9",
        "ATTINY202-SSNR",
        "SOIC8",
        "V33 LAMP_K QUAL CONT OPT_N UPDI PTT_N GND",
        "Independent orange supervisor; program by fixture before testing audio",
        pins="VDD PA6 PA7 PA1 PA2 PA0 PA3 GND",
    )
    add("TP7", "", "Probe", "UPDI", "U9 only; share TP3 GND and TP4 voltage sense", fit="BARE", val="UPDI")
    C(36, "100n", "V33 GND", "U9 local bypass")
    # SCES417M Table 7-1: Y = NOT(C ? A : B). A=0, C=OPT_N, B=QUAL.
    add(
        "U10",
        "SN74LVC1G98DCKR",
        "DCK6",
        "QUAL GND GND MIC_OE_N V33 OPT_N",
        "Schmitt optical veto on both gates: disabled when dark OR unqualified",
        pins="B GND A Y VCC C",
    )
    C(37, "100n", "V33 GND", "U10 local bypass")
    add("D7", "E6C0603SEAC1UDA", "Orange", "LAMP_A LAMP_K", "Orange only / dedicated light pipe", pins="A K")
    add(
        "Q3",
        "ALS-PT19-315C/L177/TR8",
        "Optical",
        "OPT_N GND",
        "Sample light from D7 in baffled window",
        pins="C E",
    )
    add("R38", "0603WAF3300T5E", "R0603", "V33 LAMP_A", "Orange current limit", val="330R")
    R(39, "10K", "CONT GND", "Continuous request defaults off at reset")
    R(40, "47K", "V33 OPT_N", "Dark or open sensor inhibits")
    R(41, "47K", "V33 MIC_OE_N", "Both buffers disabled if U10 floats")
    R(42, "10K", "QUAL GND", "Missing or blank supervisor inhibits")
    C(4, "100n", "V33 GND", "U4 bypass")
    C(5, "100n", "V33 GND", "microphone bypass")
    R(3, "47K", "RAW_CLK GND", "hold clock source low at reset")
    R(4, "47K", "RX_PDM GND", "quiet receiver when inhibited")
    R(5, "47K", "MIC_DATA GND", "terminate undriven half cycles")
    R(6, "10K", "MIC_CLK GND", "force clock off when inhibited")
    R(7, "33R", "CLK_DRV MIC_CLK", "clock edge damping")
    R(8, "2K2", "V33 PTT_N", "key bias and contact load")
    add(
        "SW1",
        "B3FS-1010P",
        "Thumb",
        "GND GND PTT_N PTT_N",
        "0.98 N momentary PTT; housing-guided cap",
        fit="SMT",
        pins="NO_1 NO_2 NO_3 NO_4",
    )
    add(
        "D1",
        "APTF1616LSEEZGKQBKC",
        "APTF1616",
        "V33 K_R K_G K_B",
        "common anode; halo under thumb",
        pins="CA RED GREEN BLUE",
        code="C3019103",
    )
    R(9, "1K", "K_R RED", "red sink")
    # Isolated elements, mirrored across the package: 1-4,2-3 or 1-8,2-7,3-6,4-5.
    add(
        "RN1",
        "2D02WGF4700TCE",
        "Array2D02",
        "K_G K_B BLUE GREEN",
        "RGB green and blue; 1-4, 2-3 independent",
        pins="G1 B1 B2 G2",
        val="2x470R",
    )
    add(
        "J1",
        "USB4135-GF-A",
        "GCT_USB4135",
        "GND VBUS CC1 CC2 VBUS GND GND GND GND GND",
        "5 V charge only; bottom entry",
        pins="B12 B9 A5 B5 A9 A12 SH1 SH2 SH3 SH4",
        code="C5438410",
    )
    for i, cc in [(2, "CC1"), (3, "CC2")]:
        add(
            "D" + str(i),
            "TPD2E2U06DRLR",
            "DRL5",
            "- - " + cc + " GND VBUS",
            "USB input and CC ESD",
            pins="NC1 NC2 IO1 GND IO2",
            code="C1972959",
        )
    add(
        "RN2",
        "4D02WGF5101TCE",
        "Array4D02",
        "CC1 - - CC2 GND - - GND",
        "USB-C Rd; 1-8 and 4-5 independent; inner elements unused",
        pins="A1 B1 C1 D1 D2 C2 B2 A2",
        val="4x5K1",
    )
    add(
        "U2",
        "BQ25185DLHR",
        "DLH10",
        "SYS BAT - CE_N GND TS VSET ISET - VBUS GND",
        "single-cell power path, charge held off",
        pins="SYS BAT STAT2 CE_N GND TS ILIM ISET STAT1 IN EP",
        code="C19725033",
    )
    C(6, "10u", "SYS GND", "system bypass")
    C(7, "4u7", "BAT GND", "cell bypass")
    C(8, "4u7", "VBUS GND", "USB bypass")
    R(14, "2K", "ISET GND", "150 mA nominal programmed rate; disabled")
    R(15, "18K", "VSET GND", "4.2 V / ILIM500")
    R(16, "10K", "SYS CE_N", "charge disabled by default")
    R(17, "0R", "CE_N CE_ALLOW_N", "hold open until pack and thermal qualification", fit="DNP")
    add(
        "RT1",
        "NTCLE413E2103F404A",
        "Leads",
        "NTC GND",
        "10k 3435 K; 40 +/-5 mm leads; hand attach bead to cell; check reach and strain relief",
        code="C17215901",
        fit="HAND",
        pins="NTC RET",
    )
    add(
        "J2",
        "XY-S2B-PH-SM4-TB",
        "XY_PH2",
        "GND BAT - -",
        "left entry; lower + upper -; verify actual pack polarity",
        pins="NEG POS MP1 MP2",
    )
    add(
        "U3",
        "AP2112K-3.3TRG1",
        "SOT25",
        "SYS GND RUN - V33",
        "600 mA LDO; low battery dropout",
        pins="IN GND EN NC OUT",
    )
    C(9, "4u7", "SYS GND", "LDO input")
    C(10, "10u", "V33 GND", "LDO output")
    add(
        "SW2",
        "JS102011SAQN",
        "Slide",
        "SYS RUN GND",
        "LDO enable; bottom right, left ON, right OFF (front view)",
        pins="THROW1 WIPER THROW3",
    )
    # WM8904 Rev 4.1 pp. 9, 76–77, 177–178. Only the headphone outputs are enabled.
    add(
        "U5",
        "WM8904CGEFL/RV",
        "FL32",
        "- SCL SDA V33 GND V18 V18 CPCA GND CPCB CP_P CP_N HPL GND HPR - "
        "GND - V18 MBIAS VMID GND V18 - - - - BOOT BCLK LRCLK - AUDIO_DIN GND",
        "QFN32 + grounded paddle; GPIO0 MCLK after boot; ADC, mic and line drivers off",
        pins="GPIO1 SCLK SDA DBVDD DGND DCVDD CPVDD CPCA CPGND CPCB CPVOUTP CPVOUTN HPOUTL HPOUTFB HPOUTR LINEOUTL "
        "LINEOUTFB LINEOUTR MICVDD MICBIAS VMIDC AGND AVDD IN2R IN1R IN2L IN1L MCLK BCLK LRCLK ADCDAT DACDAT EP",
    )
    C(11, "100n", "V33 GND", "DBVDD 4")
    C(12, "100n", "V18 GND", "DCVDD 6")
    C(13, "4u7", "V18 GND", "AVDD 23")
    C(14, "4u7", "V18 GND", "CPVDD 7")
    C(15, "100n", "V18 GND", "MICVDD 19")
    for i, nets, label in [
        (16, "CPCA CPCB", "fly 8–10"),
        (17, "CP_P GND", "positive pump 11"),
        (18, "CP_N GND", "negative pump 12"),
    ]:
        add(f"C{i}", "GRM188R61A225KE34D", "C0603", nets, label + "; check effective C at 2 V", val="2u2")
    C(19, "4u7", "VMID GND", "VMIDC 21")
    C(20, "4u7", "MBIAS GND", "MICBIAS 20 bypass only; no microphone")
    for i, channel in enumerate("LR"):
        C(21 + i, "100n", f"HP{channel} Z{channel}", "headphone stability before disconnect")
        R(43 + i, "20R", f"Z{channel} GND", "headphone stability return")
    add(
        "U8",
        "TS5A22362DRCR",
        "DRC0010J",
        "V33 HPL TIP GND AMP_EN GND AMP_EN GND RING HPR GND",
        "GPIO4 low: ground both jack signals, isolate codec; high: pass stereo",
        pins="VCC NO1 COM1 NC1 IN1 GND IN2 NC2 COM2 NO2 EP",
    )
    C(34, "100n", "V33 GND", "switch pin 1 bypass")
    R(37, "10K", "AMP_EN GND", "both switch selects low at reset")
    add("U6", "AP2112K-1.8TRG1", "SOT25", "V33 GND V33 - V18", "DAC core LDO", pins="IN GND EN NC OUT")
    C(27, "1u", "V33 GND", "U6 input")
    C(28, "4u7", "V18 GND", "U6 output")
    add(
        "RN3",
        "4D03WGF2201T5E",
        "Array4D03",
        "SCL - - SDA V33 - - V33",
        "I2C pull-ups; 1-8 and 4-5 independent; inner elements unused",
        pins="A1 B1 C1 D1 D2 C2 B2 A2",
        val="4x2K2",
    )
    add(
        "J3",
        "PJ-342B-TX-SMT",
        "PJ342B",
        "GND TIP CONTACT GND RING -",
        "3.5 mm TRRS stereo; 2 and 5 common, 3-4 closed empty, meter before powering",
        pins="RET2 TIP TIP_NC RET5 RING1 R1_NC",
    )
    R(21, "1K", "TIP GND", "empty-jack return and output bleed")
    R(22, "47K", "JACK V33", "GPIO35 high when contact opens")
    R(23, "2K2", "CONTACT JACK", "limit detect contact current")
    R(24, "1K", "RING GND", "output bleed")
    for i, n in enumerate(("TIP", "RING", "CONTACT"), 4):
        add(f"D{i}", "PESD5V0S1BA,115", "ESD323", n + " GND", "bidirectional jack ESD", pins="IO RET")
    add(
        "U7",
        "TLV7012DDFR",
        "DDF8",
        "COLD_OK NTC COLD_REF GND NTC HOT_REF HOT_OK VBUS",
        "dual ratiometric battery temperature window",
        pins="OUTA INA_N INA_P VEE INB_P INB_N OUTB VCC",
    )
    add(
        "Q1",
        "2N7002BKS,115",
        "SC88",
        "GND COLD_OK CE_ALLOW_N FET_MID HOT_OK FET_MID",
        "series conditional pull-down behind open R17",
        pins="S1 G1 D2 S2 G2 D1",
    )
    R(30, "12K", "VBUS NTC", "external bead bias")
    R(31, "12K", "VBUS COLD_REF", "window high side")
    R(32, "10K", "COLD_REF HOT_REF", "window span")
    R(33, "11K", "HOT_REF GND", "window low side")
    R(34, "10K", "COLD_OK GND", "default cold inhibit")
    R(35, "10K", "HOT_OK GND", "default hot inhibit")
    R(36, "10K", "TS GND", "TI TS bias only; external window gates CE instead")
    C(30, "100n", "VBUS GND", "window comparator decoupling")
    assert data.keys() == PLACEMENT.keys()
    # Bind an exact catalog code only to reflow placements. Keep bare contacts,
    # hand leads and the charge-inhibit DNP out of the assembler list.
    codes = {
        "WM8904CGEFL/RV": "C323845",
        "TS5A22362DRCR": "C2673211",
        "2D02WGF4700TCE": "C425354",
        "4D02WGF5101TCE": "C425290",
        "4D03WGF2201T5E": "C414564",
        "GRM188R61A225KE34D": "C86013",
        "RC0603FR-0720RL": "C125758",
        "ATTINY202-SSNR": "C2052951",
        "SN74LVC1G98DCKR": "C485081",
        "E6C0603SEAC1UDA": "C375450",
        "ALS-PT19-315C/L177/TR8": "C146233",
        "0603WAF3300T5E": "C23138",
        "TLV7012DDFR": "C2871502",
        "2N7002BKS,115": "C68181",
        "RC0603FR-0712KL": "C114659",
        "RC0603FR-0711KL": "C137801",
        "PJ-342B-TX-SMT": "C388632",
        "AP2112K-1.8TRG1": "C176944",
        "PESD5V0S1BA,115": "C19224",
        "ESP32-MINI-1-N4": "C2980305",
        "CL31A226KPHNNNE": "C5672",
        "CL10B104KB8NNNC": "C1591",
        "RC0603FR-0710KL": "C98220",
        "CL10B105KA8NNNC": "C29936",
        "74LVC2G125DP,125": "C513290",
        "MSM261DHT006": "C51928215",
        "RC0603FR-0747KL": "C105579",
        "RC0603FR-0733RL": "C108661",
        "RC0603FR-072K2L": "C114662",
        "B3FS-1010P": "C231324",
        "APTF1616LSEEZGKQBKC": "C3019103",
        "RC0603FR-071KL": "C22548",
        "USB4135-GF-A": "C5438410",
        "TPD2E2U06DRLR": "C1972959",
        "BQ25185DLHR": "C19725033",
        "CL21A106KAYNNNE": "C15850",
        "CL21A475KPFNNNE": "C96454",
        "RC0603FR-072KL": "C105576",
        "RC0603FR-0718KL": "C114610",
        "XY-S2B-PH-SM4-TB": "C54582899",
        "AP2112K-3.3TRG1": "C51118",
        "JS102011SAQN": "C221660",
    }
    assert {p["mpn"] for p in data.values() if p["fit"] == "SMT"} == set(codes)
    for p in data.values():
        if p["fit"] == "SMT":
            assert not p["code"] or codes[p["mpn"]] == p["code"]
            p["code"] = codes[p["mpn"]]
    return data


def first_pin(ref):
    # XKB numbers the six physical J3 terminals 2 through 7.
    return 2 if ref == "J3" else 1


def contract():
    return {
        f"{r}.{i}": n if n != "-" else ""
        for r, d in setup().items()
        for i, n in enumerate(d["nets"], first_pin(r))
    }
