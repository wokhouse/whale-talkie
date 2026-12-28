#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include "main/dac.h"
#ifdef IDF_DIVIDER
#include "sdkconfig.h"
#include "hal/hal_utils.h"
// v5.5 rtc_clk_apll_coeff_calc results for a 40 MHz crystal. Check both
// the driver's frequency and the integer clock-tree register readback.
static void divider(unsigned rate,unsigned source,unsigned od,unsigned s0,unsigned s1,unsigned s2) {
    assert(CONFIG_XTAL_FREQ==40);
    uint64_t num=40000000ULL*(((4+s2)<<16) | (s1<<8) | s0);
    unsigned hz_read=num/((od+2)<<17);
    hal_utils_clk_info_t cfg={.src_freq_hz=source,.exp_freq_hz=rate*SYSCLK_FS,
        .max_integ=256,.min_integ=1,.max_fract=64};
    hal_utils_clk_div_t d={0};
    unsigned hz=hal_utils_calc_clk_div_frac_accurate(&cfg,&d);
    assert(d.integer==2 && !d.numerator && d.denominator && hz==source/2);
    assert(clock_plan_ok(rate,hz_read,true,d.integer,d.numerator,cfg.exp_freq_hz/(rate*64)));
    assert(hz_read>=16000000 && 40ULL*hz_read<=1000000000);
    printf("IDF: %u Hz -> APLL readback model %u Hz, internal %u Hz, BCLK /3\n",rate,hz_read,hz);
}
#endif
int main(void) {
    // GPIO0 carries the raw APLL, not the divided clock inside I2S1.
    assert(mclk_window(44100,500,8467) && mclk_window(44100,500,8468));
    assert(mclk_window(48000,500,9216));
    const unsigned rates[]={44100,48000};
    for (unsigned i=0;i<2;i++) {
        unsigned rate=rates[i];
        unsigned hz=rate*384, margin=hz/100000;
        assert(clock_plan_ok(rate,hz-margin,true,2,0,3));
        assert(clock_plan_ok(rate,hz+margin,true,2,0,3));
        assert(!clock_plan_ok(rate,hz-margin-1,true,2,0,3));
        assert(!clock_plan_ok(rate,hz+margin+1,true,2,0,3));
        assert(!clock_plan_ok(rate,50000000,true,2,0,3));
        assert(!clock_plan_ok(rate,hz,false,2,0,3));
        assert(!clock_plan_ok(rate,hz,true,3,0,3));
        assert(!clock_plan_ok(rate,hz,true,2,1,3));
        assert(!clock_plan_ok(rate,hz,true,2,0,4));
        for (int us=499;us<=1501;us++) {
            int64_t target=(int64_t)us*rate*384;
            int lo=(int)((target*975+999999999)/1000000000);
            int hi=(int)(target*1025/1000000000);
            assert(hi<32767);
            bool valid=us>=500 && us<=1500;
            assert(mclk_window(rate,us,lo)==valid && mclk_window(rate,us,hi)==valid);
            assert(!mclk_window(rate,us,lo-1) && !mclk_window(rate,us,hi+1));
            assert(!mclk_window(rates[1-i],us,(int)(target/1000000)));
            const int wrong[]={0,64,192,256,512};
            for (unsigned j=0;j<sizeof wrong/sizeof *wrong;j++)
                assert(!mclk_window(rate,us,(int)((int64_t)us*rate*wrong[j]/1000000)));
        }
    }
    assert(!mclk_window(48000,500,-1) && !mclk_window(48000,500,32767));
    assert(!mclk_window(32000,500,6144));
#ifdef IDF_DIVIDER
    divider(44100,16934398,9,93,80,5);
    divider(48000,18432006,8,76,55,5);
#endif
    puts("GPIO0 clock window: both rates, absent, swapped, out of range OK");
}
