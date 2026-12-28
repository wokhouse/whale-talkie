#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef RED
static uint8_t tick(uint8_t pins, uint8_t edges) { (void)pins; (void)edges; return 64; }
static void reset(void) {}
#else
#include "guard.h"
static void reset(void) { state = (Guard){0}; }
#endif

/* Raw PORTA levels. Expected output is the actual PA7:PA6 latch byte. */
enum { IDLE=12, ESP=14, PTT=4, BOTH=6, LIGHT=4, OFF=64, LED=0, OPEN=128 };
static unsigned long checks;
static void run(int line, int n, uint8_t pins, uint8_t edges, uint8_t expect)
{
    for (int i=0; i<n; ++i) {
        uint8_t got=tick(pins,edges);
        ++checks;
        if (got!=expect) {
            fprintf(stderr,"line %d sample %d: expected %u got %u\n",line,i+1,(unsigned)expect,(unsigned)got);
            exit(1);
        }
    }
}
#define T(n,p,o) run(__LINE__,n,p,0,o)
#define E(p,e,o) run(__LINE__,1,p,e,o)
static void ready(void) { reset(); T(12,IDLE,OFF); }
static void qualify(uint8_t req)
{
    ready(); T(1,req,LED);
    T(20,(uint8_t)(req^LIGHT),LED);
    T(1,(uint8_t)(req^LIGHT),OPEN);
}
static void locked(void) { T(500,IDLE,OFF); T(500,ESP,OFF); T(500,ESP^LIGHT,OFF); }
int main(void)
{
    reset(); T(500,BOTH,OFF);
    qualify(ESP); T(100000,ESP^LIGHT,OPEN);
    T(1,IDLE^LIGHT,LED); T(99,PTT^LIGHT,LED); T(1,PTT^LIGHT,OFF);
    T(2,PTT^LIGHT,OFF); T(10,PTT,OFF); T(1,PTT,LED);
    T(20,PTT^LIGHT,LED); T(1,PTT^LIGHT,OPEN);
    T(100,PTT,LED); locked();
    qualify(PTT); E(PTT^LIGHT,8,LED);
    qualify(ESP); E(ESP^LIGHT,2,LED);
    qualify(ESP); E(ESP^LIGHT,4,LED); T(99,ESP^LIGHT,LED); locked();
    qualify(ESP); T(1,BOTH^LIGHT,OPEN); T(1,PTT^LIGHT,LED);
    qualify(BOTH); T(1,ESP^LIGHT,OPEN); T(1,PTT^LIGHT,LED);
    reset(); T(3,IDLE^LIGHT,OFF); locked();
    ready(); T(1,ESP^LIGHT,OFF); locked();
    ready(); E(ESP,4,OFF); locked();
    ready(); T(40,ESP,LED); T(100,ESP,LED); locked();
    qualify(ESP); T(100,IDLE^LIGHT,LED); T(5,IDLE^LIGHT,OFF); locked();
    ready(); T(1,ESP,LED); T(20,ESP^LIGHT,LED); E(ESP^LIGHT,2,LED);
    ready(); T(1,ESP,LED); T(20,ESP^LIGHT,LED); E(ESP^LIGHT,4,LED);
    ready(); T(1,ESP,LED); T(20,ESP^LIGHT,LED); T(1,ESP,LED); T(99,ESP^LIGHT,LED); locked();
    ready();
    for (int i=0;i<500;++i) {
        T(1,ESP,LED); T(19,ESP^LIGHT,LED); T(1,IDLE^LIGHT,LED);
        T(99,ESP^LIGHT,LED); T(1,ESP^LIGHT,OFF); T(10,ESP,OFF);
    }
    printf("PASS %lu raw GPIO checks\n",checks);
    return 0;
}
