#pragma once
#include "stream.h"

typedef struct { bool pressed, continuous; uint32_t edge; } session_t;
typedef struct { unsigned slot[2]; } peaks_t;

// The single RX owner destroys the channel on every mode transition.
static inline bool current(session_t start,session_t now) {
    if (start.continuous) return now.continuous;
    return !now.continuous && start.pressed && now.pressed && start.edge==now.edge;
}

static inline bool meter(peaks_t *p,session_t start,session_t now,const int16_t *pcm,
                         size_t bytes,uint32_t then,uint32_t ms) {
    if (!current(start,now) || ms-then>20 || !bytes || bytes%4) {
        *p=(peaks_t){0};
        return false;
    }
    for (size_t i=0;i<bytes/sizeof *pcm;i++) {
        int v=pcm[i];
        unsigned mag=v<0 ? -v : v;
        if (mag>p->slot[i%2]) p->slot[i%2]=mag;
    }
    return true;
}

typedef struct { unsigned pos; uint32_t since; } command_t;
static inline bool command(command_t *c,char ch,bool mode,uint32_t now) {
    static const char word[]="listen";
    if (ch=='!') { c->pos=0; return false; }
    if (!c->pos) c->since=now;
    if (ch=='\r' || ch=='\n') {
        bool match=c->pos==sizeof word-1 && now-c->since<=2000;
        c->pos=0;
        return mode || match;
    }
    if (c->pos<sizeof word-1 && word[c->pos]==ch) ++c->pos;
    else c->pos=sizeof word; // reject the whole malformed line
    return mode;
}
