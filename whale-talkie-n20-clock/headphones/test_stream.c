#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include "main/stream.h"
int main(void) {
    for (unsigned f=0;f<16;f++) for (unsigned m=0;m<16;m++) {
        unsigned want=(m==1 || m==2 || m==4)?(f==1?48000:f==2?44100:0):0;
        assert(sbc_rate(f,m)==want);
    }
    gate_t g={0};
    assert(!ready(&g,UINT32_MAX-20,1,false,1,true));
    assert(!ready(&g,28,1,false,1,true));
    assert(ready(&g,29,1,false,1,true));
    assert(!ready(&g,30,1,false,3,true)); // bounce between polls
    assert(!ready(&g,80,1,true,3,true));
    assert(!ready(&g,90,1,false,3,true));
    assert(!ready(&g,140,0,false,3,true));
    assert(!ready(&g,200,2,false,3,true));
    assert(!ready(&g,300,1,false,3,false));
    assert(!ready(&g,400,1,false,3,true));
    assert(ready(&g,450,1,false,3,true));
    assert(fresh(4,4,UINT32_MAX-9,90));
    assert(!fresh(4,4,UINT32_MAX-9,91));
    assert(!fresh(4,5,10,11));
    for (unsigned rate=44100;rate<=48000;rate+=3900) {
        unsigned fade=0;
        int32_t slots[4];
        uint8_t pcm[]={0,128,255,127,0,0,0,64};
        assert(!convert(slots,4,pcm,7,rate,&fade));
        assert(!convert(slots,3,pcm,8,rate,&fade));
        assert(!fade);
        for (unsigned j=0;j<rate/20;j++) {
            assert(convert(slots,4,pcm,4,rate,&fade));
            assert(slots[0]==(int32_t)(-32768LL*16384*j/(rate/20-1)));
            assert(slots[1]==(int32_t)(32767LL*16384*j/(rate/20-1)));
        }
        assert(convert(slots,4,pcm,8,rate,&fade));
        assert(slots[0]==INT32_MIN/4 && slots[1]==32767*16384 && !slots[2] && slots[3]==16384*16384);
        fade=0;
        assert(convert(slots,4,pcm,4,rate,&fade) && !slots[0] && !slots[1]);
    }
    puts("native stereo, fade, gate, freshness OK");
}
