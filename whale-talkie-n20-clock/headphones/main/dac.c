#include "dac.h"

// WM8904 Rev 4.1. One owner. Keep transport/readback faults distinct from
// cancellation, including a NACK on the same transfer as a GPIO edge.
static bool fault, biased, outputs, prepared, connected;
static unsigned running_rate;
enum { SYS=4, DSP=6, MUTE=0x208, RAMP=0x200,
       HP=21, DAC=160 }; // -36 dB analog, -12 dB digital

static bool off(bool error) {
    if (!hp_disconnect()) error=true;
    fault|=error;
    prepared=connected=false;
    return false;
}
static bool guard(void) { return dac_guard() || off(false); }
static bool wr(uint8_t reg,uint16_t value) {
    return guard() && (dac_write(reg,value) || off(true)) && guard();
}
static bool rd(uint8_t reg,uint16_t *v) {
    return guard() && (dac_read(reg,v) || off(true)) && guard();
}
static bool check(uint8_t reg,uint16_t mask,uint16_t want) {
    uint16_t v;
    return rd(reg,&v) && ((v&mask)==want || off(true));
}
static bool delay_ms(unsigned ms) {
    while (ms--) {
        if (!guard()) return false;
        dac_wait(1);
    }
    return guard();
}
static bool poll(uint8_t reg,uint16_t mask,unsigned tries) {
    while (tries--) {
        uint16_t v;
        if (!rd(reg,&v)) return false;
        if ((v&mask)==mask) return true;
        if (!delay_ms(4)) return false;
    }
    return off(true);
}

// Rev 4.1 p.100: only R22 is guaranteed accessible without MCLK when
// the ESP has reset but the codec is still running. Preserve source/polarity
// until SYS is confirmed disabled. This downward path ignores cancellation.
bool dac_quiesce(void) {
    uint16_t before,after;
    if (!hp_disconnect() || !dac_read(22,&before)) return false;
    uint16_t disabled=before&0xc000;
    if (!dac_write(22,disabled) || !dac_read(22,&after) || (after&0xd00f)!=disabled) return false;
    return !disabled || (dac_write(22,0) && dac_read(22,&after) && !(after&0xd00f));
}
static bool live(void) {
    return guard() && (clocks_ok(running_rate) || off(true)) && guard();
}
// Tables 61–63: direct MCLK /2, SYSCLK = 192fs for both rates.
static bool clocked(void) {
    return check(20,1,1) && check(21,0x3c07,0x805) && check(116,7,0);
}
// R22 has already proved SYS off, so the bus works without MCLK (p.100).
// Reset restores /1, which requires periods >=80 ns. Never reset under
// raw APLL. Preserve the other R20 bits; prove /2 before routing GPIO0.
static bool prepare_clock(void) {
    uint16_t div;
    return check(0,0xffff,0x8904) && wr(0,0) && delay_ms(2) &&
           check(22,0xd00f,0) && check(0,0xffff,0x8904) && check(33,8,8) &&
           check(90,255,0) && check(18,15,0) && check(126,0xc0,0) &&
           rd(20,&div) && (!(div&1) || off(true)) && wr(20,div|1) &&
           wr(21,0x805) && clocked() && check(22,0xd00f,0);
}
static bool status(uint16_t mute) {
    // Ignore VU strobe readback. Check both channels and all unused paths.
    return live() && check(0,0xffff,0x8904) && check(22,0xd00f,DSP) &&
           check(4,0x0d,9) && check(5,0x47,0x43) && check(6,3,0) && check(12,3,0) &&
           check(14,3,3) && check(15,3,0) && check(18,15,12) &&
           check(24,0x1fff,0x50) && check(25,0x3ddf,14) && check(27,0xfff,64) &&
           check(30,255,DAC) && check(31,255,DAC) && check(33,0x1e4e,mute) &&
           check(57,0x17f,HP) && check(58,0x17f,HP) && check(61,15,0) &&
           check(67,15,3) && check(77,0x303,0x303) && check(90,255,255) &&
           check(94,255,0) && check(98,1,1) && check(104,1,0) && clocked() && live();
}

bool dac_start(unsigned rate) {
    if (!hp_disconnect() || fault || running_rate || (rate!=44100 && rate!=48000)) return off(true);
    if (!clocks_idle() || !dac_quiesce()) return off(true);
    if (!prepare_clock()) return false;
    if (!clocks_start(rate)) return off(true);
    running_rate=rate;
    if (!live() || !check(22,0xd00f,0) || !clocked() || !live() ||
        !wr(22,SYS) || !check(22,0xd00f,SYS) || !check(0,0xffff,0x8904)) return false;

    // Philips slave, 32-bit stereo. Load paired volumes while the DAC is
    // muted, before DC calibration. No ZC timeout dependency, no bypass.
    if (!wr(24,0x50) || !wr(25,14) || !wr(27,64) || !wr(33,MUTE) ||
        !wr(30,DAC) || !wr(31,0x100|DAC) || !wr(57,HP) || !wr(58,0x80|HP) ||
        !wr(61,0) || !wr(104,0) || !check(33,0x1e4e,MUTE) ||
        !check(57,0x17f,HP) || !check(58,0x17f,HP)) return false;

    // Tables 41, 52 and 88: manually omit the LINEOUT steps and servo 2/3.
    // Use the sequencer's bias values, including its startup-only bits.
    biased=true;
    if (!wr(4,0x1a) || !delay_ms(1) || !wr(5,0x47) || !delay_ms(6) ||
        !wr(5,0x43) || !delay_ms(1) || !wr(4,0x1b) || !delay_ms(1) ||
        !wr(14,3) || !delay_ms(1) || !wr(22,DSP) || !delay_ms(1) ||
        !wr(18,12) || !delay_ms(4) || !wr(4,0x0b) || !delay_ms(1) ||
        !wr(98,1) || !delay_ms(6) || !wr(90,0x11) || !delay_ms(1) ||
        !wr(90,0x33) || !delay_ms(1) || !wr(67,3) || !delay_ms(1) ||
        !check(77,0x303,0) || !wr(68,0x30) || !poll(77,0x303,125) || !live() ||
        !wr(90,0x77) || !delay_ms(1)) return false;
    outputs=true;
    if (!wr(90,0xff) || !delay_ms(2) || !status(MUTE) || !wr(33,RAMP) ||
        !delay_ms(15) || !status(RAMP)) return false;
    prepared=true;
    return true;
}

bool dac_connect(void) {
    if (!prepared || fault) return off(true);
    prepared=false; // a single-use authorization, not an automatic unmute
    if (!status(RAMP) || !guard()) return false;
    if (!hp_connect()) return off(dac_guard());
    if (!guard()) return false;
    connected=true;
    return true;
}
bool dac_ok(void) {
    if (!connected || fault) return off(true);
    return status(RAMP);
}

// Only downward transitions here, even if an edge cancelled the startup.
// Stop before removing MCLK. Never raise the switch or retry a bus fault.
static bool power_down(void) {
    if (biased) {
        if (!dac_write(33,MUTE)) return false;
        dac_wait(15);
        if (outputs && !dac_write(90,0x77)) return false;
        dac_wait(1);
        if (!dac_write(90,0) || !dac_write(67,0) || !dac_write(98,0) ||
            !dac_write(18,0) || !dac_write(22,SYS) || !dac_write(14,0) ||
            !dac_write(4,0x0a) || !dac_write(5,0x42)) return false;
        dac_wait(300); // Table 89: VMID discharge before dropping the divider
        if (!dac_write(5,0) || !dac_write(4,8)) return false;
    }
    return true;
}
bool dac_stop(void) {
    off(false);
    bool ok=!fault;
    if (running_rate) {
        if (ok) ok=power_down();
        // Even after a bus fault, try the R22-only escape with GPIO4 low.
        // If we cannot confirm SYS off, keep TX running auto-cleared zeros;
        // the owner latches off and never changes the clock underneath U5.
        if (!dac_quiesce() || !clocks_stop()) ok=false;
    }
    running_rate=0;
    biased=outputs=fault=false;
    return ok;
}

