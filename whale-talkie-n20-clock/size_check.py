"""Reproduce the whole-mm port-cluster sweep, independent of M3 coordinates.

Translate the ports and USB protection group along their facing axes, keeping
all other component courtyards and angles fixed. An overlap is enough to
reject a diameter with this placement. Not a proof over other layouts.
"""

import json
import sys
from itertools import combinations
from pathlib import Path
import pcbnew as k
from shapely.affinity import translate
from rim import courts, turn


def sweep(p):
    b = k.LoadBoard(str(p / "talk.kicad_pcb"))
    shapes = dict(courts(b))
    assert len(shapes) == 98
    cases = {}
    for diameter in (56, 57, 58):
        trial = dict(shapes)
        for n, a in [("J3", -30), ("SW2", 30), ("J1", 0), ("RN2", 0), ("D2", 0), ("D3", 0)]:
            trial[n] = translate(trial[n], *turn((0, (diameter - 58) / 2), a))
        cases[diameter] = [[n, m] for n, m in combinations(sorted(trial), 2) if trial[n].intersects(trial[m])]
    assert not cases[58] and all(cases[d] for d in (56, 57))
    return cases


if __name__ == "__main__":
    print(json.dumps(sweep(Path(sys.argv[1]).resolve()), indent=2))
