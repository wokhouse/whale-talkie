# 002 · N20 clock placement experiment

**Use the short branch if the board can be programmed before the button cap goes on.** The [short-branch board](selected/talk.kicad_pcb) moves only R2 and TP5. The [fixture-compatible board](fixture/talk.kicad_pcb) keeps every placement, including the programming row. Both have the same revised clock return. These are KiCad studies, not fabrication packages. Both still say N20 on the silk. Do not mix files or order from this folder.

[Short-branch placement](selected/assembly.png) · [front](selected/front.png) · [rear](selected/rear.png) · [measurements](results/selected.json) · [fixed fixture measurements](results/fixture.json)

## What changed

The clock runs on the front from ESP32 GPIO0 (U1.21) to WM8904 MCLK (U5.28). BOOT is also the reset strap. The direct run is 16.9702 mm on every board. The fork is 0.15 mm from the ESP pad centre; the shared part counts once. Coverage is the length of the direct trace centreline above connected rear ground after drilling. It is not a measurement of impedance, return current, emissions or signal quality.

| From saved KiCad board and films | Original | Fixture retained | Short branch |
|---|---:|---:|---:|
| Ground directly below MCLK | 20.33% | 72.22% | 72.22% |
| Longest break in that coverage | 7.031 mm | 2.220 mm | 2.220 mm |
| Fork to programming contact | 21.180 mm | 21.180 mm | 6.341 mm |
| BCLK / LRCLK opposite ground | 12.68% / 4.91% | 23.99% / 18.94% | 23.99% / 18.94% |
| Audio data opposite ground | 50.67% | 50.67% | 50.67% |
| Rear ground under radio shield | 71.94% | 71.84% | 71.84% |
| Plated vias | 241 | 248 | 248 |

The **routing change** accounts for the main clock improvement, not resistor rotation. The local edit shifts BOOT, PTT_N, RED, V33, SDA and SCL tracks and adds ground ties. The first routing pass reduced BCLK coverage to 7.08%. A final ground via at (33.95, 25.75) connects a rear pour under the bit clock. This last step is common to both delivered boards. The number of uncovered MCLK spans increases from two to four even though each is shorter.

The **placement change** cuts 70.06% from the branch. R2 moves from (36.10, 37.10) to (36.05, 36.27), still at 0°. TP5 moves from (37.60, 46.55) to (36.73, 38.02), leaving TX/RX/GND/3V3 alone. Coordinates are mm on the original 64 mm virtual canvas, Y down, centre (32, 32). One AMP_EN via moves 0.35 mm left; the four individual barrel-open checks still keep both selects connected to R37. Rebuild the fixture and check probe clearance. TP5 is now 7.656 mm from the centre of a nominal 10 mm radius cap. Plan for bare-board access only. The closest moved courtyard pair is 0.080 mm apart. The board already contains a 0.050 mm R14–R15 gap. These are courtyard gaps, not copper spacing.

## What the genetic search actually tested

`evolve.py` adapts the screen-coordinate rotation, sampled angle mutations, recombination and hard legality filters from the earlier `pack_demo/evolve_pack.py` experiment (source SHA-256 `c98d2fb04e3dfaba55634f3c86a4e4b1e2d7f595ac1dd97bbc113ac911936779`). It is a local two-part specialization, not a whole-board repack or a call to a generic placer on routed copper. The ESP32, codec, cap axis, ports, optics, mics, mounting pattern, mechanical perimeter and all other poses stay fixed. The branch path and short supply tap are scored using the rotated land centres instead of a general airwire estimate. Via, pad, trace and courtyard checks filter proposals. Full refills and artwork checks run on finalists, not every proposal.

TP5 is restricted to a narrow probe lane (X 36.71–36.73, Y 37.70–38.53), to clear U1, allow the IO0 legend and use the same front escape. R2 has a bounded pocket and a supply-facing land constraint. Each mode tried 960 proposals per seed (42, 157, 2026); free angles are snapped to 0.1° for export, ordinary placements to 90°. The score includes feed length, hull area, branch alignment and motion, not only branch length. All three free-angle winners kept R2 at 0°. The selected cardinal result measured 6.34052 mm, the free-search winner 6.35459 mm, and the best-scoring explicitly tilted example of at least 1° measured 6.34390 mm at −1.1°. No useful advantage from tilt in this pocket. No global optimum claimed.

The [original](results/control.json), [routing only](results/fixed.json), [orthogonal](results/square.json), [free](results/any.json) and [tilt diagnostic](results/offaxis.json) receipts isolate the search comparison **before** the last bit-clock ground via. [Orthogonal runs](results/ortho-search.json) and [free runs](results/free-search.json) include acceptance counts and paths. The fixture and selected receipts above are **after** that via. Do not use the intermediate routes instead.

## Reproduce

From this folder use `bash reproduce.sh` for the short-branch build, or `bash reproduce.sh ../../whale-talkie-n20-clock fixture` for the fixed fixture. `search` runs only the proposal tests; `all` rebuilds all arms. Use an absolute private `TMPDIR`, KiCad CLI 10.0.6, `PYTHON` pointing at the KiCad MCP/pcbnew interpreter, and the [N20 dependencies](../../whale-talkie-n20-clock/requirements.txt) on its Python path. The study checks the frozen input manifest, copies the board into a private scratch folder and prints that folder. There is no dependency on the original experimental placer checkout. `study.py` uses source-specific route indices; the manifest pin prevents reuse on another board.

`fast.sh` plots the lettering and drills to recompute the artwork windows. The original `review.sh` runs ERC, two refill/DRC passes with schematic parity and saved-board comparison, plotted connectivity, legend, privacy, audio, fault, port and mechanical checks. `readback.py` reads actual saved tracks, subtracts drills, follows plated connections from U1 ground and checks lengths against the generator's separate receipt. The border negative test intentionally moves four components off the permitted area; its noisy failing DRC is expected on that disposable board only. The selected project, manifest, BOM and positions were compared on clean replays; the source schematic and BOM are unchanged. The outline and nonplated drill plots match after excluding export timestamps.

## Verdict: PARTIAL

Keep the local genetic search for short branches, and score the reference plane separately. Prefer the 0° resistor here. Bench-check reset strapping, signal levels, duty cycle and ringing at U5.28 with TP5 high impedance and the fixture detached at playback. Check the other clocks and on-body RF. Verify cap, probe and case fit. Keep R17 unpopulated. The original [N20 + clock firmware and safety holds](../../whale-talkie-n20-clock/README.md) still apply. No hardware testing or production sign-off.
