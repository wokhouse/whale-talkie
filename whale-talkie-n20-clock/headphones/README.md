# whale-talkie N20 — APLL headphone clock bench

For a separately signed-off, isolated N20 bench only. Not a release image,
an N19 update, a hardware sign-off or permission to listen. Original ESP32,
Classic BR/EDR, ESP-IDF v5.5, 4 MB, one app. No speaker, analog recording,
headset mic, HFP, HID, AVRCP gain control or dictation transport.

**TP5 must be released (fixture high impedance) before normal reset release
and throughout runtime.** GPIO0 is the flash strap with R2 pulling up; it
becomes a push-pull clock to U5.28, not a fixture input. Do not drive it
high or low, hold BOOT, or leave an auto-program circuit asserting it. Only
strap low for intentional ROM download at reset. Use a high-impedance probe.

## Offline build

Run in Bash. The cached Zig command below is for this host. With a system C11
compiler, omit the `ZIG=` assignment and use `unset ZIG; export CC=cc` instead.
Use a fresh `OUT` outside the source tree for each clean build.

```bash
cd /path/to/whale-talkie-n20-clock/headphones  # in a disposable project copy
export OUT="$(realpath ..)/out"
mkdir -p "$OUT/tmp"
export TMPDIR="$OUT/tmp" PYTHONDONTWRITEBYTECODE=1
export ZIG_GLOBAL_CACHE_DIR="$OUT/zig-global" ZIG_LOCAL_CACHE_DIR="$OUT/zig-local"
export ZIG="$(uv run --offline --no-project --with ziglang==0.14.1 python -B -c 'import pathlib,ziglang;print(pathlib.Path(ziglang.__file__).with_name("zig"))')"
bash check.sh
source ~/esp/esp-idf-v5.5/export.sh
idf.py --version
bash check.sh link
```

`check.sh link` reruns the tests, then uses `IDF_TARGET=esp32`,
`IDF_COMPONENT_MANAGER=0` and `idf.py -B "$OUT/build" -D SDKCONFIG="$OUT/sdkconfig" build`.
Only the build is requested. Ignore IDF's printed post-build flash suggestions.
Outputs: `build/n20_hp.elf`, `build/n20_hp.bin`, symbol list `nm.txt` and
interrupt/reconnect disassemblies under `OUT`. It checks the N20 Bluetooth
name in the binary, linked sink, codec, TX, PDM and interrupt symbols, and
GPIO4-low and guard calls in Xtensa instructions. The `.xt.prop` removal is
on an inspection copy only. Assembly checks target IDF v5.5's GCC 14.2 toolchain.

## Hard mute and playback ownership

U8 is now a TS5A22362DRCR, **not** an I2C peripheral. GPIO4 (`AMP_EN`, R37
10 kΩ to ground) drives both IN pins 5/7. LOW connects jack tip/ring (COM
3/9) to ground (NC 4/8), isolating HPL/R. HIGH selects NO 2/10. GPIO33 is
unconnected and never configured. There is no codec reset wire.

* Preload LOW before output enable, before NVS or Bluetooth. GPIO35 HIGH =
  inserted, GPIO36 LOW = PTT, both externally biased. Either edge runs the
  IRAM handler: pull GPIO4 low, advance the playback generation, then count
  PTT edges separately. No I2C, debounce or queue work in the interrupt.
  Profile, link, format and play-state transitions also disconnect first.
* An isolated source sees `whale-talkie N20` (discoverable, SSP no I/O,
  unauthenticated). Accept only a single SBC 44.1 or 48 kHz selection with
  joint stereo, stereo or dual channel. Preserve L/R. Require connected,
  STARTED, valid format, inserted, no capture inhibit and 50 ms stability.
* The output task starts a fresh auto-clearing I2S1 TX channel in silence.
  `dac_start` **never raises GPIO4**. After successful startup and a FIFO
  reset, `dac_connect` consumes readiness once, repeats live checks and calls
  the only HIGH path. `hp_connect` checks generation, jack and capture on
  both sides of the write under the same lock as emergency disconnect.
  Only then admit PCM. No remote pause or manual UART unlock: a continuing
  stream must pass a full new arm after a cancelled session.
* Bluedroid supplies S16LE. Copy whole frames without waiting, at most 24
  queued blocks of 512 bytes; keep one generation per callback. Drop old
  generations. Malformed PCM, overflow or a current block older than 100 ms
  at dequeue invalidates playback. No drift correction. A fresh 50 ms ramp
  on actual frames ends at PCM /4. Both DAC channels use 0xA0 (−12 dB), both
  headphone channels 0x15 (−36 dB), paired update strobes, zero-cross off.
  Nominal total −60.04 dB relative to unity, **not a hearing limit**.
* Poll codec status with a 50 ms service interval even without PCM. On exit
  ground the jack before codec or DMA teardown. A normal stop uses the
  headphone-only disable order, VMID discharge, verified system clock off,
  then stops I2S1. A bus error, timeout, bad readback, failed switch command,
  TX error or failed teardown terminates playback until reboot. In particular,
  a NACK concurrent with cancellation is still an error. On a codec fault
  attempt R22 shutdown with GPIO4 already low. If it cannot be verified,
  leave the auto-clearing TX channel running rather than change clocks.
  No further playback is allowed. U5 may still be powered.
  Inspect and power-cycle on the bench; the switch is not power isolation.

## WM8904CGEFL/RV register plan

[Cirrus WM8904 Rev 4.1, July 2018](https://statics.cirrus.com/pubs/proDatasheet/WM8904_Rev4.1.pdf),
checked against the original data sheet (PDF SHA-256
`e74e730e96a0be14ee8b3f848db267c1b63bd877ee2a8c46f1644979e1d671b5`).
Register numbers below are decimal. Use the QFN-32 column on p. 9, not the
ball numbers in Fig. 71. HPOUTL/R 13/15, HPOUTFB 14 grounded, ADCDAT 31 NC.

1. I2C0 SCL14/SDA13 to pins 2/3, 400 kHz, 7-bit `0x1a` (write byte `0x34`).
   One register byte, 16-bit MSB-first value; repeated START for reads
   (pp. 120–121). On boot before Bluetooth, and before each new TX channel,
   `dac_quiesce` holds GPIO4 low and accesses **only R22** (p. 100 exception
   even with no MCLK after an ESP-only reset). Clear SYS/DSP enables without
   changing source or polarity, verify disabled, then select direct MCLK and
   verify. A failed boot check prevents radio startup. A later fault latches
   playback off. No transition reconfigures a live system clock.
2. With SYS off, the register map works without MCLK (p. 100). Check the
   ID, reset via R0, then recheck ID, mute and power. Preserve the other R20
   bits and set MCLK_DIV=1. Write R21 `0x0805` (192fs, 44.1/48 kHz).
   Confirm both settings, FLL off and SYS off **before** driving GPIO0.
   Never issue a software reset with fast MCLK present: reset restores /1.
3. I²S1 is Philips stereo master, 32 bits per slot. GPIO25/26/27 feed
   DACDAT/BCLK/LRCLK pins 32/29/30. I²S1 requests 192fs internally. The
   audio PLL (APLL) supplies 384fs. The ESP and WM8904 each divide by two;
   I²S1 divides again by three for BCLK. The microphone path stays on I²S0.

   | Sample rate | GPIO0 → U5.28 (384fs) | SYSCLK (192fs) | BCLK (64fs) |
   |---:|---:|---:|---:|
   | 44.1 kHz | 16.9344 MHz | 8.4672 MHz | 2.8224 MHz |
   | 48 kHz | 18.432 MHz | 9.216 MHz | 3.072 MHz |

   These are nominal rates, not measurements. [IDF v5.5](https://github.com/espressif/esp-idf/blob/v5.5/components/esp_driver_i2s/i2s_common.c#L536-L562)
   can reuse an occupied APLL. Initialize I²S with the MCLK output unused.
   Reject an incompatible source, programmed frequency (±10 ppm relative to
   the nominal crystal), fractional divider or wrong bit divider. Preload
   four silent 240-frame blocks. Route the raw APLL to CLK_OUT1 explicitly,
   enable TX and require one more silent block to pass through DMA.

   Before enabling SYS, check GPIO0 with the pulse counter and read back
   the codec dividers again. Count rising edges for 500–1500 µs, allowing
   ±2.5%. Check again after calibration, before reconnect and during service.
   A missing clock, wrong rate or excessive scheduling delay fails closed.
   R22 = `0x0004` (SYS), later `0x0006` (+DSP). R24/25/27 = `0x50/0x0E/0x40`
   (slave). No FLL or fallback clock. After verified SYS shutdown, disable TX,
   return GPIO0 to the pulled-up strap, stop CLK_OUT1, then release I²S1.
4. Tables 41–42, 45, 52, 88–89: manually sequence bias/VMID, HP PGAs,
   DSP clock, stereo DACs only, pump, R90 `0x11` → `0x33`, servo channels
   0/1 (R67 `3`, R68 `0x30`). Require clear then complete R77 `0x0303`
   within 125 polls before R90 `0x77` → `0xFF`. The servo loop waits at
   least 4 ms between attempts; scheduling and bus time add latency. Keep
   DAC mute during calibration. Verify settings, clear mute with soft ramp,
   wait 15 ms, recheck. Never run the default write sequencer: it powers
   LINEOUT too. Line PGAs/drivers, ADCs, input PGAs, MICBIAS, analog bypass,
   sidetone and Class W dynamic mode stay off. No speaker or codec capture.

## Open gates before any hardware sign-off

**Scope GPIO0 and U5.28 before sign-off.** This variant uses selector `0x6`
instead of `0xF`, which [ESP-IDF v5.5 warns about](https://github.com/espressif/esp-idf/blob/v5.5/components/esp_hw_support/esp_clock_output.c#L242).
The warning is not a measured fault. Do not bypass the counter.
Check boot strapping, TP5 release, first and last edges, register access,
ESP-only restart with U5 powered, 44.1 ↔ 48 changes, silent gaps and capture
transitions. Verify R20 bit 0 before the first clock edge. Check every MCLK
period ≥40 ns and duty 40–60% (Rev 4.1 p. 25, DIV=1), BCLK period ≥ MCLK
period and BCLK/LRCLK/data timing at the codec. Include loss of codec power
while the ESP runs: an independent reset can clear DIV before polling detects
it. Firmware cannot enforce the /1 limit (≥80 ns) during that fault. The
counter cannot verify the PCB connection, jitter, pulse width or duty.

On a separately authorized bench, use dummy loads only. Check 1.8 V and 3.3 V
rails, grounding and the 20 Ω + 100 nF series network from each headphone
output to ground **before** U8 (pp. 76–77, 178). Verify both switch states,
jack contact polarity and partial plugs, both PTT/jack edges during setup
and TX, blocked/restarted capture, link loss, clock loss, hung bus, reset,
brownout and ESP-only restart. Measure latency, switch transients, DC, actual
levels, channel isolation, distortion, dropouts and thermal behavior. No jack
feedback detects a stuck selector, stuck-high detect, shorted load or firmware
hang with GPIO4 driven high. No pairing, Mac, acoustic or privacy qualification.

## Offline coverage

`test_dac.c` drives production `main/dac.c` with a register fixture. It checks
wire formatting, ESP-only reset, rate changes, clock faults, incomplete or
stale servo, gain, forbidden writes, one-shot release, status corruption and
shutdown. Inject NACK, edge and both together at each startup/connect/service
transaction and NACK at each shutdown transaction, at both rates. `test_stream.c`
covers SBC fields, debounce, rollover, queue age and asymmetric stereo fades.
`test_clock.c` rejects absent, swapped, old 256fs, out-of-window and wrong
divider configurations. `check.sh link` uses the installed IDF fractional
divider and fixed APLL coefficient vectors for a 40 MHz crystal. It checks
the linked CLK_OUT1 arguments and the startup and teardown call order.
Host tests use `-O2 -DNDEBUG -Wall -Wextra -Werror` with test assertions enabled.
They do not simulate the ESP scheduler, DMA timing, analog circuits or radio.

## Internal microphones and bench controls

Use N20 hardware with the independent optical controller. U9 is unchanged.
On reset GPIO23 relies on the board pulldown. Firmware preloads LOW. With no
request there is no RX channel. Hold SW1 (GPIO36 active low, external bias)
for PTT. PTT alone never raises GPIO23. Allow 15 ms for press filtering plus
channel startup, hardware qualification and microphone settling.

On the isolated UART0 console (115200 8N1), send exactly `listen` then Enter
within two seconds to request continuous mode. Send `!` without Enter to
return to PTT only. No echo or line editing. The request is not saved. Closing
the terminal does **not** cancel it. Reset or power down if control is lost.
While continuous is on, releasing SW1 does not stop RX. If SW1 is held when
`!` arrives, RX restarts in PTT mode. D1 is common anode, active low: blue
(GPIO21) idle, green (GPIO19) PTT request, red (GPIO18) continuous request,
off on RX fault. These are software states, not evidence of access.

GPIO23 HIGH is only a request. Independent hardware sees that request OR
physical SW1, drives dedicated orange, qualifies actual light first and owns
both gates. Firmware has no gate or orange output and no proof input. Even a
blocked path can yield PCM and nonzero peaks. Never infer optical safety from
levels, D1 or a timer. Verify on a scope that both paths stay blocked before
qualification and close on proof loss or last request release. Include rapid
repress, reset, ambient light, D1 interference and LED/sensor failure tests.

I2S0 master RX uses GPIO32 CLK, GPIO34 DIN, both PDM slots, DSR_16S,
nominal 2.048 MHz clock, 16 kHz signed 16-bit stereo PCM. Check clock edges,
data handoff and slot order by exciting one port at a time. Every half second
the console reports two absolute peaks (0–32768, in DMA order), not samples.
Only transient DMA and a wiped read buffer carry mic PCM. No recording,
loopback, headset input, HFP or upload. Driver deletion is not secure RAM erasure.

Either request inhibits media, grounds the jack and invalidates queued playback.
PTT edges also advance a separate button counter so a release/repress during
a read cannot reuse that block. Jack and Bluetooth events do not cancel RX.
On release in PTT mode or mode change, discard peaks and disable/delete RX
before reuse. Reads are 80 frames with a 15 ms driver timeout. Software stop
is task scheduled, not instantaneous. A short/error read or interval over
20 ms within a current session latches a fault, drops GPIO23 and keeps media
muted until reset. Check timing under radio load and verify fresh playback
after release. A held physical button can still request hardware access on fault.

`test_capture.c` covers command framing and expiry, mode overlap, media inhibit,
release/repress, invalid lengths, time wrap, stale intervals and independent
slot peaks. The link check also checks the advertised name in the binary and
PDM, playback and emergency-path symbols. Neither check exercises a board.
