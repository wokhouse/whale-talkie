"""N20 fixed centre lines (mm, PCB coordinates, F/B); all layer changes are through vias."""

from pathlib import Path
import json


def route(pos, nets):
    tracks, vias = json.loads(Path(__file__).with_name("routing.json").read_text())
    assert all(
        net in nets.values() and layer in ("F", "B") and width >= 0.15 and a != b
        for net, layer, width, a, b in tracks
    )
    assert all(net in nets.values() for net, x, y in vias)
    return tracks, vias
