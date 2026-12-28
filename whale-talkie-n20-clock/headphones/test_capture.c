#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include "main/capture.h"

int main(void) {
    gate_t g={0};
    bool ptt=false, continuous=true;
    bool blocked=capture_active(ptt,continuous);
    bool first=ready(&g,0,1,blocked,1,true);
    bool later=ready(&g,60,1,blocked,1,true);
    assert(!first && !later);
    assert(!capture_active(false,false) && capture_active(true,false));
    assert(capture_active(true,true));
    // Release + re-press between reads: level alone looks unchanged.
    session_t start={true,false,7}, again={true,false,9}, idle={false,false,8};
    session_t on={false,true,8}, both={true,true,9};
    assert(!current(start,again) && !current(start,idle) && !current(idle,idle));
    assert(!current(start,(session_t){false,false,7}));
    assert(!current(on,idle) && !current(on,again) && !current(start,both));
    assert(current(on,both) && current(both,on));
    int16_t pcm[]={-32768,2,3,-42};
    peaks_t peak={0};
    bool ok=meter(&peak,start,start,pcm,sizeof pcm,UINT32_MAX-10,9);
    assert(ok && peak.slot[0]==32768 && peak.slot[1]==42);
    ok=meter(&peak,start,again,pcm,sizeof pcm,0,1);
    assert(!ok && !peak.slot[0] && !peak.slot[1]);
    assert(!meter(&peak,start,idle,pcm,sizeof pcm,0,1));
    assert(!meter(&peak,on,on,pcm,6,0,1));
    assert(!meter(&peak,on,on,pcm,sizeof pcm,0,21));
    command_t cmd={0};
    bool mode=false;
    const char *line="badlisten\nlistenx\n";
    while (*line) mode=command(&cmd,*line++,mode,0);
    assert(!mode);
    line="listen";
    while (*line) mode=command(&cmd,*line++,mode,1);
    mode=command(&cmd,'\n',mode,3001);
    assert(!mode);
    line="listen\r\n";
    while (*line) mode=command(&cmd,*line++,mode,4000);
    assert(mode);
    mode=command(&cmd,'!',mode,4001);
    assert(!mode);
    puts("capture: mode, inhibit, stale sessions, stereo peaks OK");
}
