"""N20 wire relief: test the actual milled contour and two nominal wire gauges."""
import json
import math
import sys
from pathlib import Path
import shapely as s
from rim import courts, k
from verify import copper, local, primitives, gp


def check(d):
    film = copper(d, 'Edge_Cuts')
    # Independent datum in the front-view frame. Do not use the board generator.
    q = s.Point(3.03, 30.76)
    v = (28.97, 1.24)
    r = math.hypot(*v)
    arcs = [g for g in primitives(d, 'Edge_Cuts') if isinstance(g, gp.Arc)]
    relief = [g for g in arcs if math.dist(local(g.cx, g.cy), q.coords[0]) < .001]
    assert len(relief) == 1, 'missing battery-lead relief'
    g = relief[0]
    assert abs(math.dist(local(g.x1, g.y1), q.coords[0]) - 2.60) < .001
    cap = q.buffer(2.6, 256)
    board = k.LoadBoard(str(d / 'talk.kicad_pcb'))
    ct = dict(courts(board))
    header = board.FindFootprintByReference('J2')
    pins = {p.GetNumber(): k.ToMM(p.GetPosition()) for p in header.Pads()}
    assert header.GetOrientationDegrees() == -90 and pins['3'][0] < pins['1'][0]
    assert abs((pins['1'][1] + pins['2'][1])/2 - 50 - q.y) < 1e-5
    assert .82 < cap.distance(ct['J2']) < .83
    assert all(cap.distance(g) > 2 for n,g in ct.items() if n!='J2')
    # Example gauge, not a wire specification. Both wires fit behind the old rim.
    def wires(rad):
        return [s.Point(4.1, q.y + t).buffer(rad, 128) for t in (-1, 1)]
    pair = wires(.75)
    assert pair[0].distance(pair[1]) > .49
    for wire, pin in zip(pair, ("1", "2")):
        assert abs((pins[pin][1] - 50) - wire.centroid.y) < .00001
    stock = s.Point(32,32).buffer(29,1024)
    assert all(stock.covers(p) and cap.covers(p) and p.distance(film) > .30 for p in pair)
    assert not any(cap.covers(p) for p in wires(1.25)), 'oversize control'
    metal = [copper(d, layer) for layer in ('F_Cu', 'B_Cu')]
    assert all(p.distance(cap) >= .300 for p in metal)
    return dict(wire_centers_mm=[[round(w.centroid.x,3),round(w.centroid.y,3)] for w in pair],
                min_gap_inside_original_circle_mm=round(min(w.distance(stock.boundary) for w in pair),4),
                wire_to_wire_mm=round(pair[0].distance(pair[1]),4), center_mm=[3.03,30.76], axis_offset_mm=round(abs((pins["1"][1]+pins["2"][1])/2-50-q.y),5), courtyard_gap_mm=round(cap.distance(ct["J2"]),4), root_radius_mm=2.6, depth_mm=round(29-r+2.6,4),
                example_wire_od_mm=1.5, gauge_edge_gap_mm=round(min(p.distance(film) for p in pair),4),
                copper_to_root_mm=[round(p.distance(cap),4) for p in metal], physical_fit_tested=False)

if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
