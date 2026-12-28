#pragma once
#include <stdint.h>
#include <stdbool.h>

// WM8904 Rev 4.1, pp. 120-121. 0x34 is the WRITE byte, not the 7-bit address.
#define WM8904_ADDR 0x1a
static inline void wm_pack(uint8_t data[3],uint8_t reg,uint16_t value) {
    data[0]=reg;
    data[1]=(uint8_t)(value>>8);
    data[2]=(uint8_t)value;
}
static inline uint16_t wm_unpack(const uint8_t data[2]) {
    return (uint16_t)((data[0]<<8)|data[1]);
}

// I2S1 and U5 each divide the same raw APLL by two.
enum { SYSCLK_FS=192, MCLK_FS=2*SYSCLK_FS };

// IDF can reuse an APLL already configured by another peripheral. Verify
// the programmed rate (10 ppm, not a crystal tolerance test) before muxing.
static inline bool clock_plan_ok(unsigned rate,uint32_t source,bool apll,
                                 unsigned div,unsigned frac,unsigned bit_div) {
    if ((rate!=44100 && rate!=48000) || !apll || div!=2 || frac || bit_div!=3) return false;
    uint32_t expected=rate*MCLK_FS, margin=expected/100000;
    return source>=expected-margin && source<=expected+margin;
}

// Count rising edges at the GPIO0 pad. Gross rate check (±2.5%), not a
// substitute for measuring duty cycle, jitter or the signal at U5.28.
static inline bool mclk_window(unsigned rate,int64_t us,int edges) {
    if ((rate!=44100 && rate!=48000) || us<500 || us>1500 || edges<=0) return false;
    int64_t target=us*rate*MCLK_FS;
    int64_t actual=edges*1000000LL;
    return actual*40>=target*39 && actual*40<=target*41;
}

// R22-only recovery before radio startup; then the output task owns clocks.
bool dac_quiesce(void);
// Start NEVER connects. Keep MCLK through the verified codec shutdown.
// Always stop, including after cancellation. A false stop latches the owner off.
bool dac_start(unsigned rate);
bool dac_connect(void);
bool dac_ok(void);
bool dac_stop(void);

// Board callbacks. Edges pull the physical switch low independently of I2C.
bool clocks_idle(void);
bool clocks_start(unsigned rate);
bool clocks_ok(unsigned rate);
bool clocks_stop(void);
bool hp_disconnect(void);
bool hp_connect(void);
bool dac_guard(void);
void dac_wait(unsigned ms);
bool dac_write(uint8_t reg,uint16_t value);
bool dac_read(uint8_t reg,uint16_t *value);
