"""N20 has a prescribed 1 mm radial inset from N17, not a new free packing.
Check the triangle against the board's transformed courtyards and nominal cell.
All coordinates use the virtual N13 datum (100, 50), looking through the front.
"""

import json, math, sys
from pathlib import Path
import shapely as s
from shapely.affinity import rotate
import pcbnew as k
from rim import courts, clock
from test_radial import CENTER, N17

RESERVE = 3.35
CELL_CENTER = (31.1, 30.65)
CELL_CLOCKWISE = 6.0


def cell():
    x, y = CELL_CENTER
    return rotate(s.box(x - 14.5, y - 18, x + 14.5, y + 18), CELL_CLOCKWISE, origin=CELL_CENTER)


def pack(board):
    ct = dict(courts(board))
    assert len(ct) == 98
    slot = s.LineString([(30.4, 7.3), (33.6, 7.3)]).buffer(2.1, 512)
    antenna = s.box(51.65, 22.75, 64, 41.25)
    seats = {}
    angles = []
    for name, old in N17.items():
        fp = board.FindFootprintByReference(name)
        assert fp.IsLocked()
        x, y = k.ToMM(fp.GetPosition())
        xy = (round(x - 100, 6), round(y - 50, 6))
        pt = s.Point(xy)
        radius = math.dist(xy, CENTER)
        angle = clock(xy[0] - 32, xy[1] - 32)
        delta = angle - clock(old[0] - 32, old[1] - 32)
        gain = math.dist(old, CENTER) - radius
        assert abs(gain - 1) < 0.000003
        # Keep H1 clear of the cord and H2 clear of the full antenna exclusion.
        assert abs(delta - ({"H1": 0.2, "H2": 1.4, "H3": 0}[name])) < 0.00001
        assert 29 - radius >= 4.90 and pt.distance(slot) - RESERVE >= 0.35
        assert pt.distance(cell()) - RESERVE >= 0.65 and pt.distance(antenna) - RESERVE >= 0.30
        nearest, ref = min((pt.distance(g) - RESERVE, n) for n, g in ct.items())
        assert nearest >= 0.30, (name, ref, nearest)
        angles.append(angle)
        seats[name] = dict(
            xy_mm=xy,
            clockwise_from_top_deg=round(angle, 5),
            nearest_ref=ref,
            component_gap_mm=round(nearest, 5),
            center_to_edge_mm=round(29 - radius, 6),
            web_mm=round(29 - radius - 1.7, 5),
            increase_mm=round(gain, 5),
            cell_gap_mm=round(pt.distance(cell()) - RESERVE, 5),
            antenna_keepout_gap_mm=round(pt.distance(antenna) - RESERVE, 5),
            slot_gap_mm=round(pt.distance(slot) - RESERVE, 5),
        )
    arcs = [b - a for a, b in zip(angles, angles[1:] + [angles[0] + 360])]
    assert min(arcs) >= 85 and max(arcs) <= 155
    return dict(
        board_diameter_mm=58,
        seat_diameter_mm=2 * RESERVE,
        seats=seats,
        spacings_deg=[round(a, 5) for a in arcs],
        minimum_component_gap_mm=min(v["component_gap_mm"] for v in seats.values()),
        cell_center_mm=CELL_CENTER,
        cell_clockwise_deg=CELL_CLOCKWISE,
        cell_corners_mm=[[round(t, 6) for t in p] for p in list(cell().exterior.coords)[:-1]],
    )


if __name__ == "__main__":
    board = k.LoadBoard(str(Path(sys.argv[1]).resolve() / "talk.kicad_pcb"))
    print(json.dumps(pack(board), indent=2))
