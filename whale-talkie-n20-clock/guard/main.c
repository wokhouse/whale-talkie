#include <avr/io.h>
#include <avr/wdt.h>
#include "guard.h"

_Static_assert(PA1_REQ == PIN1_bm && PA2_OPT_N == PIN2_bm && PA3_PTT_N == PIN3_bm &&
               PA6_LED_N == PIN6_bm && PA7_GATE == PIN7_bm, "PORTA mapping");
_Static_assert((LVL_BODLEVEL2_gc | ACTIVE_ENABLED_gc | SLEEP_ENABLED_gc) == 0x45,
               "BOD fuse");

int main(void)
{
    PORTA.OUT = PA6_LED_N; /* preload both safe levels before enabling drivers */
    PORTA.DIR = PA6_LED_N | PA7_GATE;
    if (FUSE_BODCFG != 0x45 || FUSE_WDTCFG != PERIOD_32CLK_gc ||
        (FUSE_OSCCFG & FUSE_FREQSEL_gm) != FREQSEL_20MHZ_gc ||
        (FUSE_SYSCFG0 & FUSE_RSTPINCFG_gm) != RSTPINCFG_UPDI_gc ||
        FUSE_BOOTEND || FUSE_APPEND || (RSTCTRL.RSTFR & RSTCTRL_WDRF_bm))
        state.phase = LOCKED;
    RSTCTRL.RSTFR = RSTCTRL.RSTFR;
    /* Interrupts stay masked. PORT latches edges between timer samples. */
    PORTA.PIN1CTRL = PORT_ISC_FALLING_gc;
    PORTA.PIN2CTRL = PORT_ISC_BOTHEDGES_gc;
    PORTA.PIN3CTRL = PORT_ISC_RISING_gc;
    TCB0.CCMP = 3332; /* reset clock 20 MHz / 6, periodic mode */
    TCB0.CTRLA = TCB_CLKSEL_CLKDIV1_gc | TCB_ENABLE_bm;
    for (;;) {
        while (!(TCB0.INTFLAGS & TCB_CAPT_bm)) {}
        TCB0.INTFLAGS = TCB_CAPT_bm;
        uint8_t pins = VPORTA.IN;
        uint8_t edges = PORTA.INTFLAGS;
        PORTA.INTFLAGS = edges;
        uint8_t out = tick(pins, edges);
        /* Veto a release or optical transition during qualification work. */
        if (out == PA7_GATE) {
            pins = VPORTA.IN;
            edges = PORTA.INTFLAGS;
            out = tick(pins, edges); /* LIVE does not advance any timer */
        }
        VPORTA.OUT = out;
        wdt_reset();
    }
}
