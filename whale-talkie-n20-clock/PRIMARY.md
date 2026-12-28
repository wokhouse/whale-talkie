# N20 | component-side drawing checks

mm, origin body centre, +x right, +y down, dimensions x × y unless stated. **TI gives a land and stencil example. Wolfson gives the exact package, not an exact 4×4/32 stencil.** No CAD, process or sample sign-off.

## WM8904CGEFL/RV — [DM067.A, p182](https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf#page=182)

- **Rev 4.1 pp7–9,182**: 4.00 square × 0.70–0.80 high; 8 per edge, pitch 0.40; package terminal width 0.15/0.20/0.25, length 0.35/0.40/0.45; 33 GND_PADDLE 2.65/2.70/2.75 square, solder to AGND. Pin 1 IRQ/GPIO1 upper left; 1–8 down left, 9–16 right across bottom, 17–24 up right, 25–32 left across top. Mirror the bottom drawing once.[1]
- **Land estimate only.** Wolfson FL32 mini Rev1 p8, top copper image 198: dark-blue pixels (G<100, B>180), 32 component boxes, mean 0.197 wide × 0.606 radial, radius 1.866; centre 35×34 px, 3×3 vias. Scale 35.5 px over seven 0.40 pitches, ~0.079 mm/pixel; not dimensioned artwork. WAN_0118 Rev2.5 pp2,5–6 Fig9 shows **5×5** for 32 pins; do not copy.[5][4]
- **Trial, not maker dimensions:** 0.60 radial × 0.20 wide, centres ±1.90 on normal axis, tangential ±0.20/0.60/1.00/1.40; pin 1 (−1.90,−1.40). EP copper 2.75 square, mask opening 2.55 square (0.10 overlap each edge); 1:1 peripheral paste. For no open bores under paste, four 1.00 square cuts at (±0.60,±0.60), 61.5% of opening, 52.9% of copper. Rework windows if using the eval via grid. WAN pp4,8 guides max-size paddle, ≥0.10 mask overlap, divided paste clear of vias, 1:1 or 90% perimeter, stencil 0.075–0.127; no exact cuts.[4][5]
- **Process hold:** if 0.25 minimum land width applies, neither trial WM 0.20 nor TI 0.24 meets it. Widening WM to 0.25 leaves 0.15 straight gap and just 0.106 diagonal at square corners at this radius. Get process/geometry agreement before freezing.

## TS5A22362DRCR — [lands p29](https://www.ti.com/lit/ds/symlink/ts5a22362.pdf#page=29) · [paste p30](https://www.ti.com/lit/ds/symlink/ts5a22362.pdf#page=30)

- **SCDS364E pp3,20,28–30**: ZVG, VSON DRC0010J 4218878/B, 3.0±0.1 square × 0.8–1.0; terminals 0.30–0.50 long × 0.18–0.30 wide. Exposed lands and paste 10 × 0.60×0.24 R0.05 typ, x=±1.40, y=−1 to +1 step 0.50. Pin 1 VCC (−1.40,−1); 1–5 down left, 6–10 up right. Non-mask-defined preferred, mask clearance ≤0.07 per side.[2]
- **EP11** solder even if electrically open; secondary GND allowed, not replacement for 6. Central 1.65×2.40 plus four contiguous 0.25×0.50 tabs (±0.25,±1.45), total height 3.40. Optional Ø0.20 vias (±0.575,0),(0,±0.95); protect those under paste.[2]
- **0.125 stencil:** two 1.50×1.06 at (0,±0.63), four 0.25×0.34 at (±0.25,±1.53), R0.05 typ. TI labels 80%; rectangular envelopes 3.52/4.46 ≈79% including tabs.[2]
- pp3–4,15–16: IN1/2 = 5/7; low connects COM 3/9 to NC 4/8, high to NO 2/10. No all-off state; never float controls. Signal window VCC−5.5 to VCC, supply 2.3–5.5 V.[2]

## Codec wiring — [Fig38 p77](https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf#page=77) · [Fig71 pp177–178](https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf#page=177)

- pp69,76–77,178: each enabled output (13 L, 15 R) needs its own nearby shunt **output → 100 nF → 20 Ω → AGND**, before switching, not in series with headphones. Sense actual jack ground with 14 HPOUTFB; ground 17 LINEOUTFB as conservative tie. Disabled 16/18 may float without Zobels; exemption names outputs, not feedback inputs.[1]
- pp9,36–39,46,80,119: 27/25 IN1L/R also DMICDAT1/2; 26/24 IN2L/R; no IN3 on QFN. Disable unused PGAs (R12), digital mic and GPI7/8 when unused. Leave unused analogue pins open rather than hard-grounding: inference from VMID bias and R5 bit 6 VMID_BUF_ENA driving disabled inputs, not an explicit NC instruction. AC-couple used analogue inputs.[1]
- **p100: “MCLK is always required when using HPOUTL, HPOUTR, LINEOUTL or LINEOUTR.”** Route pin 28; BCLK 29, LRCLK 30, ADCDAT 31, DACDAT 32. FLL can reference BCLK/LRCLK (pp98,104,108), not evidence to omit 28. R22 always accessible; clear CLK_SYS_ENA before losing MCLK or changing source. pp25,27,100–101: direct /1 ≤12.5 MHz, /2 input ≤25 MHz; 40–60% duty. Direct 256fs = 4.096/11.2896/12.288 MHz at 16/44.1/48 kHz; ADC requires ≥256fs here, SYSCLK ≥3 MHz (≥6 MHz with DAC_OSR128).[1]
- pp9–10,19,42,177: 19 MICVDD supply 1.71–3.6 V (100 nF); 20 MICBIAS output, R6 bit 0 off by default. Fig71 is **CSP**, use names: 4.7 µF X5R each MICBIAS and VMIDC 21 close to IC, 2.2 kΩ per electret feed, 1 µF signal coupling. R7=001 at AVDD 1.8 V gives nominal 2.0 V; require MICVDD ≥ target +0.20 V. “Maximum source current” 4 mA is in TYP column. p42 permits default 000 tied supplies but p19 says 9/10 requires MICVDD>AVDD; 1.8→1.62 leaves only 0.18 V. Prefer separate higher MICVDD; verify load/headroom.[1]

## UNI-ROYAL — [SMD-SP-024 V8 pp4–5](https://www.uni-royal.cn/en/images/userfile/file/1784883089ca80ea886141ad5e.pdf#page=5)

Convex isolated, WG 1/16 W, F ±1%; circuit view pin 1 bottom left, increasing right, upper row reversed. Not a polarity mark. JLC-01-015 ed1 pp4–6,12 agrees with V8 pp2,4; V8 §7 supersedes older V6 pad table for this calculation.[3][6][7]

| MPN | elements / pairs | nominal L×W×T; part pitch | selected land x×y; centres x, y |
|---|---|---|---|
| 2D02WGF4700TCE | 470 Ω 1–4,2–3 | 1×1×0.35; 0.65±0.05 | 0.33×0.75; ±0.325, ±0.625 |
| 4D02WGF5101TCE | 5.1 kΩ 1–8,2–7,3–6,4–5 | 2×1×0.45; 0.50±0.05 | 0.30×0.75; ±0.25/0.75, ±0.625 |
| 4D03WGF2201T5E | 2.2 kΩ same four pairs | 3.2×1.6×0.50; 0.80±0.10 | 0.40×0.80; ±0.40/1.20, ±0.90 |

V8 §7 A/B/W/C/D (inner row gap/width/outer height/column gap/overall width), each ±0.10: 0.50/0.33/2/0.34/1; 0.50/0.30/2/0.22/1.82; 1/0.40/2.6/0.40/2.8. Length=(W−A)/2. P1 blank: use physical pitch rather than B+C; resulting C/D 0.32/0.98, 0.20/1.80, 0.40/2.80 all within bands. No array stencil dimensions in §7.[6]

## SHA-256 by source number

```
1 wm.pdf         e74e730e96a0be14ee8b3f848db267c1b63bd877ee2a8c46f1644979e1d671b5
2 ts5a22362.pdf  3b60241869d567831d19a28e8b352addbee938d15525c67e5bae72333b507783
3 a51p.pdf       6fc9dd06b3e4137a162b71b4057364f43615fd111871d3998918100a604aa0bc
4 wan.pdf        0bfd9b2e5c7078e5a862102b24c3d3c03a1d2601f764bf32744fff9b8dd1dcb0
5 evm.pdf        f68346c79bc8c02000ba291726e11f1494890a7debc0db95e6ec9f465c8aeaf7
6 uniNew.pdf     f2dc3df348659372904642dcd2a2d6f4246b9f9b287d0d51d261182529ca5fa6
7 uni6.pdf       13bb1151cf2490ab4f5c3a41f1048bea4152c0b7d3878eeba03e8d46eb0c3b02
```

## Sources

[1] https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf
[2] https://www.ti.com/lit/ds/symlink/ts5a22362.pdf
[3] https://datasheet.lcsc.com/datasheet/pdf/27ea7f29d169b3fd0e42802e546ced43.pdf?productCode=C425290
[4] https://statics.cirrus.com/pubs/appNote/WAN_0118_Rev_2.5.pdf
[5] https://statics.cirrus.com/pubs/manual/WM8904_6201_FL32_M_REV1_Schematic_and_Layout_rev10.pdf
[6] https://www.uni-royal.cn/en/images/userfile/file/1784883089ca80ea886141ad5e.pdf
[7] https://www.uni-royal.cn/images/userfile/file/1669017722ca80ea886141ad5e.pdf
