#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "main/dac.h"

static uint16_t r[256];
static unsigned ms, calls, fail, edge, connects, done_at, cp_at, hp_at, unmute_at;
static bool safe, plugged, reset, stuck, bad_id, reject, early, verified;
static unsigned corrupt;
static bool stale_servo, bad_source_change, clock_fail, stop_fail, clock_missing, stuck_sys;
static unsigned clock_rate, expected_rate, starts, stops, clock_checks;
static bool div_checked, ratio_checked, ignore_div, ignore_ratio, reset_during_start;

// Device fixture: interrupted ESP with codec still powered and a stale FLL source.
static void init(void) {
    memset(r,0,sizeof r);
    r[0]=0x8904; r[22]=0x4006; r[127]=4; r[90]=0xff;
    ms=calls=fail=edge=connects=done_at=cp_at=hp_at=unmute_at=0;
    stuck=bad_id=reject=early=reset=verified=false;
    safe=plugged=true;
    stale_servo=bad_source_change=clock_fail=stop_fail=clock_missing=stuck_sys=false;
    clock_rate=starts=stops=clock_checks=0;
    div_checked=ratio_checked=ignore_div=ignore_ratio=reset_during_start=false;
    corrupt=255;
}
bool clocks_idle(void) { return !clock_rate; }
bool clocks_start(unsigned rate) {
    assert(!plugged && !clock_rate && !(r[22]&4) && rate==expected_rate);
    assert(reset && div_checked && ratio_checked && r[20]==0x8c5f && r[21]==0x805);
    ++starts;
    if (clock_fail) return false;
    if (reset_during_start) { r[20]=0x8c5e; r[21]=0xc05; }
    clock_rate=rate; return true;
}
bool clocks_ok(unsigned rate) {
    ++clock_checks;
    assert(rate==clock_rate && rate==expected_rate);
    return !clock_missing;
}
bool clocks_stop(void) {
    assert(!plugged && clock_rate && !(r[22]&4));
    ++stops;
    if (stop_fail) return false;
    clock_rate=0; return true;
}
static bool step(void) {
    if (++calls==edge) { safe=false; plugged=false; }
    return calls!=fail;
}
bool dac_guard(void) { return safe; }
bool hp_disconnect(void) { plugged=false; return true; }
bool hp_connect(void) {
    assert(safe && !plugged && verified && r[90]==255 && r[77]==0x303);
    assert(r[33]==0x200 && unmute_at && ms-unmute_at>=12);
    assert(r[57]==21 && r[58]==21 && r[30]==160 && r[31]==160);
    assert(clock_rate==expected_rate && clock_checks>=3 && r[22]==6 && !r[116]);
    ++connects;
    if (reject) return false;
    plugged=true;
    return true;
}
void dac_wait(unsigned n) {
    ms+=n;
    if (early && ms>=10) safe=plugged=false;
}
bool dac_read(uint8_t reg,uint16_t *v) {
    if (!step()) return false;
    if (reg!=22 && !clock_rate) assert(!r[22] && !plugged);
    if (reg!=22 && clock_rate) assert(clock_checks && reset);
    if (reg==77 && stale_servo) r[77]=0x303;
    if (reg==77 && done_at && ms>=done_at && !stuck) {
        r[77]=0x303;
        done_at=0; // calibration completes once, not on every status read
    }
    if (reg==33 && unmute_at && ms-unmute_at>=12) verified=true;
    *v=r[reg];
    if ((reg==0 && bad_id) || reg==corrupt) *v^=1;
    if (reg==20 && !clock_rate && (*v&1)) div_checked=true;
    if (reg==21 && !clock_rate && *v==0x805) ratio_checked=true;
    return true;
}
bool dac_write(uint8_t reg,uint16_t v) {
    assert(!plugged);
    if (!step()) return false;
    if (reg!=22 && reg!=20 && reg!=21 && reg!=0) assert(clock_rate && clock_checks);
    if (!reset && reg!=22) assert(!r[22] && !reg && !bad_id);
    if (!reg) {
        assert(!clock_rate && !r[22] && !bad_id);
        div_checked=ratio_checked=false;
        memset(r,0,sizeof r); r[0]=0x8904; r[33]=8; r[20]=0x8c5e; r[21]=0xc05; r[127]=4;
        reset=true; return true;
    }
    // Never touch test registers, analog inputs, line drivers or a canned full-output sequence.
    switch (reg) {
    case 4: case 5: case 14: case 24: case 25: case 27:
    case 30: case 31: case 57: case 58: case 61: case 67: case 104: break;
    case 20: case 21: case 116:
        assert(!r[22] && !clock_rate && (reg!=116 || !v));
        if ((reg==20 && ignore_div) || (reg==21 && ignore_ratio)) return true;
        break;
    case 22:
        if (stuck_sys && (r[22]&4)) return true;
        if ((r[22]&4) && ((r[22]^v)&0x4000)) bad_source_change=true;
        if (v&4) assert(clock_rate && clock_checks && !(v&0x4000) && r[21]==0x805 && (r[20]&1));
        break;
    case 18:
        assert(!v || (v==12 && r[14]==3 && r[22]==6 && (r[33]&8)));
        break;
    case 98:
        if (v) { assert(v==1 && r[18]==12); cp_at=ms; }
        break;
    case 90:
        if (v==0x11) { assert(cp_at && ms>=cp_at+5); hp_at=ms; }
        if (v==0x33) assert(r[90]==0x11 && ms>hp_at);
        if (v==0x77 && r[90]!=0xff) assert(r[90]==0x33 && r[77]==0x303);
        if (v==0xff) assert(r[90]==0x77 && (r[33]&8));
        if (!v) assert(r[90]!=0xff);
        break;
    case 68: assert(v==0x30 && r[67]==3 && r[90]==0x33); done_at=ms+174; break;
    case 33:
        if (!(v&8)) { assert(r[90]==255 && r[77]==0x303); unmute_at=ms; }
        break;
    default: assert(false);
    }
    if (reg==30 || reg==31) { if (reg==31) assert(v&256); v&=255; }
    if (reg==57 || reg==58) { if (reg==58) assert(v&128); v&=0x17f; }
    r[reg]=v;
    return true;
}
static bool play(unsigned rate) {
    unsigned before=connects;
    if (!dac_start(rate)) return false;
    assert(!plugged && connects==before);
    return dac_connect() && dac_ok();
}
static void test(unsigned rate) {
    expected_rate=rate;
    init(); assert(play(rate) && plugged && connects==1 && starts==1 && !bad_source_change);
    assert(r[24]==0x50 && r[25]==14 && r[27]==64 && r[21]==0x805 && (r[20]&1));
    assert(!r[116] && r[5]==0x43 && r[4]==0x0b && r[14]==3 && !r[61]);
    assert(!r[6] && !r[12] && !r[15] && !r[94] && !r[104] && r[18]==12);
    unsigned n=calls;
    assert(dac_stop() && !plugged && !r[90] && !r[98] && !r[18] && !r[22] && !r[116]);
    assert(stops==1 && !clock_rate);
    unsigned end=calls;
    for (unsigned i=1;i<=n;i++) {
        init(); fail=i;
        assert(!play(rate) && !plugged);
        assert(!dac_stop()); // transport failure is not a benign cancellation
        init(); edge=i;
        assert(!play(rate) && !plugged);
        assert(dac_stop() && !plugged);
        init(); fail=edge=i;
        assert(!play(rate) && !plugged && !dac_stop());
    }
    for (unsigned i=n+1;i<=end;i++) {
        init(); fail=i; assert(play(rate)); assert(!dac_stop() && !plugged);
    }
    const uint8_t upset[]={0,4,5,6,12,14,15,18,20,21,24,25,27,30,31,33,57,58,61,67,77,90,94,98,104,116};
    for (unsigned i=0;i<sizeof upset;i++) {
        init(); assert(play(rate));
        // R33 bit 0 is reserved; flip DAC_MUTE, not a don't-care bit.
        r[upset[i]]^=upset[i]==33 ? 8 : 1;
        bool ok=dac_ok();
        if (ok) fprintf(stderr,"undetected upset R%u, now %04x\n",upset[i],r[upset[i]]);
        assert(!ok && !plugged && !dac_stop());
    }
    init(); assert(play(rate)); r[22]|=0x4000; assert(!dac_ok() && !plugged && !dac_stop());
    init(); assert(play(rate)); clock_missing=true; assert(!dac_ok() && !plugged && !dac_stop());
    init(); stale_servo=true; assert(!play(rate) && !plugged && !unmute_at && !dac_stop());
    init(); stuck_sys=true; assert(!play(rate) && !plugged && !starts && !dac_stop());
    init(); ignore_div=true; assert(!play(rate) && !plugged && !starts && !dac_stop());
    init(); ignore_ratio=true; assert(!play(rate) && !plugged && !starts && !dac_stop());
    init(); reset_during_start=true; assert(!play(rate) && !plugged && !r[22] && !dac_stop() && stops==1);
    init(); clock_fail=true; assert(!play(rate) && !plugged && reset && !dac_stop());
    init(); clock_missing=true; assert(!play(rate) && !plugged && reset && !dac_stop() && stops==1);
    init(); assert(play(rate)); stop_fail=true; assert(!dac_stop() && !plugged && stops==1);
    init(); assert(play(rate)); stuck_sys=true; assert(!dac_stop() && !plugged && !stops);
    init(); r[22]=6; assert(play(rate)); assert(dac_stop() && !bad_source_change);
    init(); r[22]=0; assert(play(rate)); assert(dac_stop() && !bad_source_change);
    init(); stuck=true; assert(!play(rate) && !plugged && !unmute_at && ms<1000 && !dac_stop());
    init(); bad_id=true; assert(!play(rate) && !plugged && !reset && !starts && !dac_stop());
    init(); reject=true; assert(!play(rate) && !plugged && !dac_stop());
    init(); early=true; assert(!play(rate) && !plugged && !connects && dac_stop());
    init(); corrupt=57; assert(!play(rate) && !connects && !plugged && !dac_stop());
    init(); assert(dac_start(rate)); safe=false; assert(!dac_connect() && !plugged && !connects && dac_stop());
    init(); assert(dac_start(rate)); clock_missing=true; assert(!dac_connect() && !plugged && !connects && !dac_stop());
    init(); assert(dac_start(rate)); assert(dac_stop()); assert(!dac_connect() && !plugged); (void)dac_stop();
    printf("%u Hz: WM8904 ready, hard gate, direct MCLK/servo, gain, status; NACK + edge at %u I/O, shutdown failures at %u I/O OK\n",rate,n,end-n);
}
int main(void) {
    assert(WM8904_ADDR==0x1a);
    uint8_t bytes[3];
    wm_pack(bytes,0x16,0x4006);
    assert(bytes[0]==22 && bytes[1]==0x40 && bytes[2]==6);
    assert(wm_unpack((const uint8_t[]){0x89,0x04})==0x8904);
    init(); assert(!dac_start(32000) && !plugged && !calls); (void)dac_stop();
    test(44100); test(48000);
    init(); expected_rate=44100; assert(play(44100) && dac_stop());
    expected_rate=48000; assert(play(48000) && dac_stop());
    expected_rate=44100; assert(play(44100) && dac_stop());
    assert(starts==3 && stops==3 && !bad_source_change);
    init(); assert(dac_quiesce() && !plugged && !r[22] && !starts && !bad_source_change);
    init(); stuck_sys=true; assert(!dac_quiesce() && !plugged && !starts);
    // Even a mistaken retry after a failed stop must never reset U5 under
    // fast MCLK. The real owner exits on the first failed stop.
    init(); assert(play(44100)); stop_fail=true;
    assert(!dac_stop() && clock_rate && !plugged);
    unsigned before=calls;
    assert(!dac_start(44100) && calls==before && !plugged);
}

