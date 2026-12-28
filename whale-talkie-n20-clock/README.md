# whale-talkie N20 · APLL clock variant

This is the original N20 board with [revised ESP32 bench firmware](headphones/README.md). The KiCad project, parts, placement, manufacturing outputs and ATtiny guard are unchanged. The ESP32 now sends its audio PLL directly to GPIO0 instead of using the I²S1 clock output selector. This avoids the selector warning in ESP-IDF v5.5. It does not establish that the old route failed or the new one works on silicon.

**Routed engineering prototype. Not an order package. Keep R17 unpopulated.** This revision uses the same Ø58 mm, 1.6 mm, two-layer board outline as N19 art. All 89 SMT placements are on the front. RT1 is hand wired. The off-board cell, mechanical parts, seven test pads and unpopulated link are separate from that count. Do not mix revisions.

[KiCad project](talk.kicad_pro) · [Board](talk.kicad_pcb) · [Schematic](schematic.pdf) · [BOM](BOM.csv) · [Placements](positions.csv) · [Verification](verification.txt)

[Native placement plot](assembly.png) · [Front ink and openings](front.png) · [Rear ink and openings](rear.png) · [Port study](rim.png). These are plots of KiCad layers, not 3D component models or measured fit. The specified finish remains red mask, white ink and ENIG.

## What changed from N19 art

| Area | N19 | N20 |
|---|---|---|
| Green and blue LED currents | R10/R11 | RN1: 470 Ω isolated 1–4 and 2–3. Red keeps R9. |
| USB-C CC1/CC2 | R12/R13 | RN2: 5.1 kΩ independent paths 1–8 and 4–5 to ground. |
| I²C clock/data | R19/R20 | RN3: 2.2 kΩ independent paths 1–8 and 4–5 to V33. |
| Playback | U5 DAC + U8 amplifier | U5 WM8904CGEFL/RV codec + U8 TS5A22362DRCR hardware stereo disconnect. |
| Control | GPIO33 reset | GPIO33 now open. GPIO0 is BOOT at reset, then the codec master clock. GPIO4 drives both U8 selects. |
| SMT packages / unique SMT order codes | 98 / 40 | **89 / 42**. Nine fewer packages per board, 108 fewer placements for twelve units. |

RN2 and RN3 have two unused elements each. Both ends of each spare remain individually open; never bus the two CC pins. Arrays combine packages, not the functions. The independent orange optical circuit, the two internal microphones, regulator chain, thermal interlock, jack sensing and independent RGB remain. No speaker, remote or headset microphone. Use only passive common-return headphones after bench qualification.

The [stock check](SUPPLY.md) and [timestamped rows](stock.csv) cover the exact 42 SMT MPNs in this build. The sample clears the 12-board quantity and 100-piece stock screens; stock is not reserved. Check the current assembly service, package, land pattern, stencil, reel and quote before ordering. These results do not establish a lower price. RT1 is a separate hand part.

## Playback and test fixture

- [WM8904 Rev 4.1](https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf#page=100) explicitly requires a master clock for the headphone outputs. N20 does **not** rely on the BCLK-only assumption in the earlier count study. R2 pulls BOOT high. Drive TP5 low only for intentional ROM entry. **Release TP5 before normal reset release and leave it high impedance throughout operation.** Never let a programming fixture drive against the clock. Use a high-impedance probe at U5.28.
- I²S1: GPIO25 → DIN32, 26 → BCLK29, 27 → LRCLK30. GPIO0 → MCLK28 at 384 times sample rate (16.9344 or 18.432 MHz nominal). Verify the WM8904 divide-by-two setting before driving this clock. The 256× figures in the original package study describe the baseline only. I²C: GPIO14 → SCL2, GPIO13 → SDA3, address 0x1A. U6 still provides 1.8 V. DBVDD runs at 3.3 V. HPOUTFB and LINEOUTFB are grounded on the local plane, not remote Kelvin-sense traces. Check crosstalk with both channels loaded.
- HPL and HPR each have a 100 nF / 20 Ω series shunt to ground **before** the disconnect (C21/R43 and C22/R44). The unused line outputs have no such network: never run the default all-output sequencer. Keep ADC, mic bias, analog bypass, and line drivers disabled. C16 must retain ≥1 µF, C17 and C18 ≥2 µF each at 2 V. Confirm actual bias, aging and tolerance, pump ripple, and loaded stability.
- GPIO4 low grounds the jack side via U8, not the codec outputs. R37 keeps both controls low with a high-impedance ESP pin. GPIO4 high passes HPL to J3.3 (tip) and HPR to J3.6 (first ring). J3.2 and J3.5 are grounded. Meter 3–4 closed empty, open seated. Check GPIO35 on insertion/removal: a moving contact may reconnect tip audio through R23 before mute. Test **32 Ω then 16 Ω dummy loads**, not ears, through boot, plug edges, PTT, continuous capture, clock or I²C faults, controller-only reset and brownout. Check DC, peak level, bass, noise, current, transients and time to mute.
- [Return screen](returns.json): 3.4499 mm of the 16.9702 mm direct clock centerline has opposite-face ground beneath it. The TP5 branch is another 21.18 mm from the fork. This is a risk indicator, not an impedance measurement. Scope duty cycle, ringing, edge timing and boot sampling with the fixture detached. Consider rerouting the reference path or source damping if waveform or radio tests fail. No firmware check at the ESP pin proves the waveform at the codec.

## Before sample use

- Read the [bench app instructions](headphones/README.md). The ESP32 app is a Bluetooth Classic stereo headphone sink and dual-PDM test. It is **not** a Mac dictation/HFP/HID release. The [ATtiny guard](guard/README.md) is a different target. The [optical test plan](MICROPHONES.md) covers false light, dark veto, release, transitions and fault behavior. Do not infer exterior visibility or stuck-controller safety from digital checks.
- Keep charge disabled. The [pack sheet](https://cdn-shop.adafruit.com/product-files/1578/Datasheet.pdf) lists two model identifiers and a 5 mA cut-off for 500 mAh. A stock N20 would target 15 mA typical termination if enabled. Confirm the actual pack, temperature window, sensor faults, charge voltage, termination, thermal rise and USB/current limits first. Meter J2.1 negative and J2.2 positive before mating. SW2 controls regulator enable, not battery isolation.
- No shell or RF release. Retain the insulated wire saddle at the J2 notch, separate mic seals, orange window, raised button underside, fastener clearances and shell-supported breakaway cord. Validate fit, switch access, jack seating, plug relief, on-body RF and battery restraint with actual parts. Confirm the printed GitHub URL before fabrication.
- [Package evidence](PRIMARY.md) distinguishes published drawings from estimates. **Actual N20 copper supersedes the trial geometries in that note**: FL32 uses 0.25 × 0.70 mm perimeter lands at 1.975 mm radius, 0.23 × 0.66 mm paste, 2.75 mm paddle with 0.10 mm mask overlap and four 1.08 mm paste cuts. The 0.40 mm pin pitch leaves 0.15 mm straight copper gaps. DRC0010J uses 0.25 mm copper width, 0.24 mm paste, tabbed 1.65 × 2.40 mm EP and six paste windows. Get assembler approval of both patterns, mask webs, solder coverage and X-ray inspection before any order.

## Rebuild

Start from a disposable copy with KiCad 10.0.6, matching footprints and pcbnew, the KiCad MCP Python library, DejaVu fonts and [dependencies](requirements.txt). Set `PYTHON` to the bridge interpreter and `TMPDIR` to private scratch. Run `bash review.sh /absolute/new/empty-destination` (destination must not exist). Run `test_border.py` and `size_check.py` with that interpreter on the result. `python3 -IBS compare_n20.py /path/to/whale-talkie-n19-art . /path/to/new-build` checks the delta and replay. See `headphones/` and `guard/` for separate builds. `SHA256SUMS` covers the review folder except itself.
