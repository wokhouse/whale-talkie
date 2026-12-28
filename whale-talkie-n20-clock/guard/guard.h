#include <stdint.h>
#include <stdbool.h>

/* Bit positions in PORTA, not package numbers. */
enum { PA1_REQ=2, PA2_OPT_N=4, PA3_PTT_N=8, PA6_LED_N=64, PA7_GATE=128 };
enum { BOOT, DARK, PROVE, LIVE, TAIL, FAULT_TAIL, LOCKED };
typedef struct { uint8_t phase, age, streak, sources; } Guard;
static Guard state;

static uint8_t tail(bool fault)
{
    state.phase = fault ? FAULT_TAIL : TAIL;
    state.age = 0;
    return 0; /* LED only */
}

static uint8_t tick(uint8_t pins, uint8_t edges)
{
    /* A latched release disqualifies that source even if asserted again. */
    uint8_t req = (uint8_t)((pins ^ PA3_PTT_N) & (PA1_REQ | PA3_PTT_N) & ~edges);
    bool lit = !(pins & PA2_OPT_N);
    bool changed = (edges & PA2_OPT_N) != 0;
    switch (state.phase) {
    case BOOT:
    case DARK:
        if (lit || changed) {
            if (state.streak || ++state.age >= 3) state.phase = LOCKED;
            break;
        }
        if (state.phase == BOOT) {
            if ((pins & (PA1_REQ | PA3_PTT_N)) != PA3_PTT_N) {
                state.streak = 0;
                break;
            }
            if (++state.streak == 11) state.phase = DARK;
            break;
        }
        if (state.streak < 11) ++state.streak;
        if (state.streak == 11 && req) {
            state = (Guard){PROVE, 0, 0, req};
            return 0;
        }
        break;
    case PROVE:
    case LIVE:
        state.sources &= req;
        if (state.streak && (!lit || changed)) return tail(true);
        if (!state.sources) return tail(false);
        if (state.phase == LIVE) return PA7_GATE;
        if (lit && ++state.streak == 21) {
            state.phase = LIVE;
            return PA7_GATE;
        }
        if (++state.age >= 40) return tail(true);
        return 0;
    case TAIL:
    case FAULT_TAIL:
        if (++state.age < 100) return 0;
        state = (Guard){state.phase == TAIL ? DARK : LOCKED, 0, 0, 0};
        break;
    default:
        state.phase = LOCKED;
        break;
    }
    return PA6_LED_N;
}
