#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

static inline bool capture_active(bool pressed,bool requested) {
    return pressed || requested;
}

// IDF 5.5 unpacked SBC CIE nibbles, not a capabilities mask.
static inline unsigned sbc_rate(unsigned freq, unsigned mode) {
    if (mode!=1 && mode!=2 && mode!=4) return 0;
    return freq==2 ? 44100 : freq==1 ? 48000 : 0;
}
typedef struct { bool tracking; uint32_t epoch, since; } gate_t;
static inline bool ready(gate_t *g, uint32_t now, int jack, bool pressed,
                         uint32_t epoch, bool streaming) {
    bool valid=jack==1 && !pressed && streaming;
    if (!valid || !g->tracking || epoch!=g->epoch) {
        *g=(gate_t){valid,epoch,now};
        return false;
    }
    return now-g->since>=50;
}
static inline bool fresh(uint32_t tag,uint32_t epoch,uint32_t then,uint32_t now) {
    return tag==epoch && now-then<=100;
}
static inline bool convert(int32_t *slots,size_t words,const uint8_t *pcm,
                           size_t bytes,unsigned rate,unsigned *fade) {
    if (!bytes || bytes%4 || bytes/2>words || (rate!=44100 && rate!=48000)) return false;
    unsigned full=rate/20-1;
    for (size_t i=0;i<bytes;i+=4) {
        for (unsigned c=0;c<2;c++) {
            const uint8_t *p=pcm+i+2*c;
            int32_t s=(int16_t)(p[0] | (p[1]<<8));
            int32_t v=s*16384; // S16 -> S32 with a fixed /4 ceiling, before the codec trims
            slots[i/2+c]=*fade>=full ? v : (int32_t)((int64_t)v * *fade / full);
        }
        if (*fade<full) ++*fade;
    }
    return true;
}
