# Independent orange-light guard — ATtiny202-SSNR

Bench candidate only. No hardware timing, analog margins or audio isolation have been measured. No ESP code, communications protocol, bootloader, self-update, programming commands or fuse writes. The flash HEX does **not** set fuses.

## Wiring contract

Verified against Microchip [Table 5-2, eight pins](https://onlinedocs.microchip.com/oxy/GUID-5A56DB3A-31E1-4F46-984F-39186535C84E-en-US-7/GUID-EAB649E9-6BCF-4013-9A95-AB5D1E79EE29.html) and [ordering table](https://onlinedocs.microchip.com/oxy/GUID-5A56DB3A-31E1-4F46-984F-39186535C84E-en-US-7/GUID-CC06B137-262F-43C8-90FD-A14C59BF9C29.html). SOIC top view, count from pin 1 mark.

| Pin | Signal | Connection |
|---|---|---|
|1|VDD|3.3 V, local bypass|
|2|PA6|LOW sinks orange LED from VDD through 330 ohms|
|3|PA7|HIGH qualifies U10 input B. R42 holds this low during reset|
|4|PA1|HIGH continuous request from ESP GPIO23, external pulldown|
|5|PA2|OPT_N, 47k to VDD, visible phototransistor collector, emitter grounded; LOW lit|
|6|PA0|UPDI only; isolated fixture pad, no ESP trace|
|7|PA3|PTT_N, 2.2k to VDD, physical switch to ground|
|8|GND|common reference|

PA7 does not directly enable either buffer. The SN74LVC1G98 (U10) drives both active-low enables. With input A grounded, B = QUAL and C = OPT_N, Y = OPT_N OR NOT QUAL. Q3 can veto firmware permission without waiting for a poll. R40 pulls the sensor high in darkness. R41 pulls the enables high if U10 is high impedance. Check the thresholds at both PA2 and U10.6. Keep the ESP off PA0, PA2, PA6 and PA7. PTT_N is read only on GPIO36. See [optical acceptance](../MICROPHONES.md).

## Behavior

TCB0 periodic polling, reset oscillator 20 MHz divided by six, CCMP 3332: 0.9999 ms nominal per tick, not calibrated wall time. No interrupt handlers. PORT latches PA1 falling, PA3 rising and PA2 both edges between polls. PA6 high / PA7 low preloaded before direction change; one output write per sample. A second live input/flag check precedes any gate-high write.

* After reset require 11 consecutive dark, both-released samples before accepting either request. Held requests at boot cannot start capture. GPIO23 **or** pressed PTT starts the LED. Only sources present at start stay eligible; each release removes that source. A later source cannot inherit time. If both started together, one uninterrupted original source suffices. A pulse train cannot add up across detected gaps.
* Gate stays low until 21 consecutive lit samples (20 intervals) with uninterrupted eligible demand. First lit sample may include the turn-on edge. Proof must finish by tick 40 after LED start. Once lit, a dark sample or further detected optical edge trips a fault, even during proof. No maximum duration on a valid hold.
* Last eligible release or loss drops PA7 on detection, nominally within one poll plus processing and propagation. The hardware optical veto must also cut both paths without CPU action on actual light loss. No debounce on closure. PA6 still sinks for 100 ticks after a release, abort or proof fault. This is a drive command, not assurance a failed LED emits. Requests cannot extend the tail.
* After normal tail the LED goes off; allow up to two initial settling samples, then demand 11 consecutive dark samples before relighting, even for an immediate re-press held through the tail. Requalification starts from zero. Unexpected light/edge after dark qualification, persistent brightness, missing proof, or loss after proof starts locks both outputs safe after any applicable tail. Fault locks are RAM-only until reset; watchdog reset itself enters lockout. Power cycle only after inspecting the fault. A continuously stuck request after arming is indistinguishable from legitimate demand.

## Build and tests

Work on a scratch copy, not in the sealed revision. From this directory on Ubuntu amd64: `bash build.sh --fetch` downloads and unpacks packages into sibling `../guard-tools` without sudo. `bash build.sh` reuses them offline. Use a clean sibling tools directory for a fresh download. Requires host C11 cc or the cached uv ziglang fallback, apt, dpkg-deb and standard shell utilities. Tested with Ubuntu stonking gcc-avr 1:16.2.0-0.1, binutils-avr 2.47-0.1, avr-libc 1:2.2.1-1build1, libmpc3 1.3.1-3 and libmpfr6 4.2.2-3; apt candidates can change. Host fallback ziglang 0.17.1. No install or flash step.

`test.c` drives the shared state machine with raw pin levels and edge flags, checking actual output bytes, including long holds, overlap, transient gaps, rapid re-press, stuck inputs and timeout boundaries. `-DRED` selects the initial always-off negative control; it must fail on LED start. Checks remain active under `-DNDEBUG`. The script runs strict `-O2` host tests, builds `-Os -mmcu=attiny202`, prints size and hashes, and compares decoded HEX against ELF flash bytes. Outputs: `../guard-build/guard.elf` and `../guard-build/guard.hex`. Tests do not simulate the AVR peripherals.

## Fixture-only provisioning (not performed)

1. Disable or disconnect both audio paths, hold ESP request low and release PTT. Use an isolated 3.3 V-compatible UPDI fixture with GND and target voltage reference; use one supply, prevent backfeed. Check device ID and pin 1. Read and save original fuses. No HV or alternate reset mode required. Keep fixture pads inaccessible in normal use.
2. Program and verify flash against HEX. Set and read back **WDTCFG (offset 0) = 0x03** (32 watchdog clocks, nominal ~32 ms, no window, fuse enabled), **BODCFG (1) = 0x45** (level 2 nominal 2.6 V, continuous active and sleep, not sampled). Use OSCCFG (2) FREQSEL=2 for 20 MHz (factory 0x7E), SYSCFG0 (5) RSTPINCFG=1 for UPDI (factory 0xF6), APPEND (7) and BOOTEND (8) both 0. Preserve unrelated and reserved bits; leave startup delay at factory setting. See `iotn202.h` fuse enums and `main.c` static checks. Reset after programming. Firmware refuses mismatched required fields. Watchdog is fed only after a timer-driven output update; a stalled loop may leave PA7 asserted until reset if light remains.
3. Remove fixture, cold boot, scope PA6/PA7, OPT_N, both OEs, microphone-side clock and processor-side data with the ESP continuously attempting capture without storing audio. Establish positive audio first. Check idle, both sources, rapid releases, short pulses, covered/disconnected LED, forced bright/dark, watchdog stall, reset, slow supply ramps and brownout, and **force PA7 high with MCU isolated** to prove loss independently cuts both paths. Measure worst-case close time and visible output over supply, temperature, optical alignment and ambient extremes before release.

The sensor proves local illumination, not human visibility, color, or source. Shield against ambient and other LEDs; test the assembled window. A detector short or substitute light arising during a sustained on interval may remain undetected until the next dark check. No periodic dark interruption during capture. Digital edge detection has finite bandwidth and flag-clear races; arbitrarily narrow pulses are not guaranteed detectable. Loss and return faster than sampling can briefly re-enable the U10 path before software reacts. A hard asynchronous request cutoff would require additional hardware. This is not tamper protection, mic power isolation, or proof that previously buffered audio was discarded.
