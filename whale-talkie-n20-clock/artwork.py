"""Monochrome N20 back print. Artwork coordinates are physical rear-view, mm.
Only add filled shapes on B.SilkS, in the existing process-local MCP build.
Use `python artwork.py measure path/to/legend-only-build` to recreate the keepouts.
"""

import hashlib, sys, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import shapely as s
from silk import HATCH_MM, entries
from verify import MOUNTS, geometry, holes, primitives, geom, gp

HERE = Path(__file__).resolve().parent
INPUT = "44716a5ceae2978cdecebc62a7666cf1d779ed37c1eec1b2f810a5e2369759ae"
# Rear view: put the face between U1 and SW1 with SW1 registered to the button axis.
SCALE = 0.285
DX = DY = SCALE
SHIFT_LEFT = 10.45
LEFT, TOP = round(32 - SHIFT_LEFT - 75 * DX, 6), round(32.0 - 88 * DY, 6)
BOTTOM = round(TOP + 176 * DY, 6)
STEP, SIDE = HATCH_MM, 0.30
ORIGIN = (0.70, 0.75)
GAP = 0.315


def measurements(d):
    # The exported 0.15 mm line apertures are lettering; solids are artwork.
    paths = primitives(d, "B_Silkscreen")
    assert all(p.polarity_dark and isinstance(p, (gp.Line, gp.ArcPoly, gp.Rectangle)) for p in paths)
    strokes = [p for p in paths if isinstance(p, gp.Line)]
    assert all(abs(p.width - 0.15) < 1e-7 for p in strokes)
    text = s.union_all([geom(p) for p in strokes], grid_size=1e-6)
    shapes = list(s.get_parts(text))
    n = sum(len(n.replace(" ", "")) + n.count("i") for f, n, *_ in entries() if f == "B")
    assert len(shapes) == n
    # Leave clean windows around every glyph, including repeated letters in the arc.
    boxes = {str(i): b for i, b in enumerate(sorted([list(round(v, 6) for v in g.bounds) for g in shapes]))}
    data = {"boxes": boxes, "bores": sorted([list(h) for kind in ["PTH", "NPTH"] for h in holes(d, kind)])}
    return data, text, strokes


def pattern():
    original = HERE / "original.png"
    assert hashlib.sha256(original.read_bytes()).hexdigest() == INPUT
    a = Image.open(original).convert("L")
    assert a.size == (150, 176) and len(a.getcolors()) == 2
    # A single flood from outside, with the original black pixels as a barrier.
    # Only enclosed light features print solid. No outline around the figure.
    exterior = a.copy()
    ImageDraw.floodfill(exterior, (0, 0), 128)
    return np.asarray(exterior) == 255, np.asarray(exterior) == 128


def print_windows(data):
    return [s.box(*b) for b in data["boxes"].values()]


def art_frame():
    board = geometry()[-1].buffer(-0.45)
    # Keep an uninterrupted track along the crown for the curved credit line.
    band = s.box(0, 0, 64, 32.0) - s.Point(32, 32.0).buffer(25.78, 256)
    return board - band - s.union_all([s.Point(q).buffer(3.45, 128) for q in MOUNTS.values()])


def stencil(data):
    p = pattern()[0].copy()
    i, j = np.nonzero(p)
    x = 64 - LEFT - j * DX
    y = TOP + i * DY
    cells = s.box(x - DX, y, x, y + DY)
    field = art_frame()
    s.prepare(field)
    valid = s.covers(field, cells)
    for objects, distance in [
        (print_windows(data), GAP),
        ([s.Point(a, b).buffer(r, 32) for a, b, r in data["bores"]], 0.18),
    ]:
        hit, _ = s.STRtree(objects).query(cells, predicate="dwithin", distance=distance + 0.0005)
        valid[hit] = False
    p[i[~valid], j[~valid]] = False
    return p


def runs(bitmap):
    # Fuse identical consecutive runs without losing a single retained pixel.
    active = {}
    for i, row in enumerate(np.vstack((bitmap, np.zeros_like(bitmap[0])))):
        spans = [tuple(r) for r in np.flatnonzero(np.diff(np.r_[False, row, False])).reshape(-1, 2)]
        for a, b in sorted(active.keys() - set(spans)):
            yield tuple(
                round(float(t), 6)
                for t in (64 - LEFT - b * DX, TOP + active.pop((a, b)) * DY, 64 - LEFT - a * DX, TOP + i * DY)
            )
        for k in spans:
            active.setdefault(k, i)


def halftone(data, p):
    # One global 45-degree checker screen. Constant size, pitch and phase,
    # including at the board edges and in every isolated patch of background.
    # Reject whole squares at exclusions, never trim them or change their size.
    ix, iy = np.meshgrid(np.arange(-2, int(64 / STEP) + 2), np.arange(-2, int(64 / STEP) + 2))
    on = (ix + iy) % 2 == 0
    x = 64 - (ORIGIN[0] + ix[on] * STEP)
    y = ORIGIN[1] + iy[on] * STEP
    r = SIDE / 2
    # Test the same rounded squares we emit. A floating-point sliver can
    # otherwise disappear on export, leaving a dot touching the silhouette.
    cells = s.set_precision(s.box(x - r, y - r, x + r, y + r), 1e-6)
    frame = art_frame()
    s.prepare(frame)
    ok = s.covers(frame, cells)
    # Preserve every dark feature of the silhouette, not only the white fills.
    outside = pattern()[1]
    figure = [s.box(*b) for b in runs(~outside)]
    for items, gap in [
        (figure, 0),
        (print_windows(data), 0.326),
        ([s.Point(a, b).buffer(r, 32) for a, b, r in data["bores"]], 0.19),
        ([s.box(*b) for b in runs(p)], 0.185),
    ]:
        hit, _ = s.STRtree(items).query(cells, predicate="dwithin", distance=gap)
        ok[hit] = False
    for cx, cy in zip(x[ok], y[ok]):
        yield tuple(round(float(v), 6) for v in (cx - r, cy - r, cx + r, cy + r))


def add(board, k, xy, mark):
    data = json.loads((HERE / "windows.json").read_text())
    p = stencil(data)
    origin = xy(0, 0)
    for prefix, boxes in [("rear-art/", runs(p)), ("rear-tone/", halftone(data, p))]:
        for j, (x, y, u, v) in enumerate(boxes):
            r = mark(k.PCB_SHAPE(board, k.SHAPE_T_RECT), prefix + str(j))
            # Round each offset to integer nm before applying the board datum.
            r.SetStart(origin + k.VECTOR2I(round(x * 1e6), round(y * 1e6)))
            r.SetEnd(origin + k.VECTOR2I(round(u * 1e6), round(v * 1e6)))
            r.SetLayer(k.B_SilkS)
            r.SetFilled(True)
            r.SetWidth(0)
            board.Add(r)


def inspect_screen(regions, data, p):
    # Character pixels and screen squares have distinct pitches and sizes.
    def bounds(g):
        assert g.equals(s.box(*g.bounds))
        return tuple(round(v, 6) for v in g.bounds)

    def is_square(b):
        return round(b[2] - b[0], 6) == round(b[3] - b[1], 6) == SIDE

    expected = list(halftone(data, p))
    boxes = [bounds(g) for g in regions]
    observed = [b for b in boxes if is_square(b)]
    assert sorted(observed) == sorted(expected) and len(set(observed)) == len(observed), (
        "missing/duplicate/uneven square"
    )
    assert sorted(b for b in boxes if not is_square(b)) == sorted(runs(p)), "character changed"
    for x, y, u, v in observed:
        col = (64 - (x + u) * 0.5 - ORIGIN[0]) / STEP
        row = ((y + v) * 0.5 - ORIGIN[1]) / STEP
        assert abs(col - round(col)) < 1e-8 and abs(row - round(row)) < 1e-8
        assert (round(col) + round(row)) % 2 == 0
    return [s.box(*b) for b in observed], [s.box(*b) for b in boxes if not is_square(b)]


def check(d):
    data, text, strokes = measurements(d)
    assert data == json.loads((HERE / "windows.json").read_text()), "stale legend/drill template"
    p = stencil(data)
    rr = list(runs(p))
    expected = s.union_all([s.box(*r) for r in rr], grid_size=1e-6)
    regions = [geom(v) for v in primitives(d, "B_Silkscreen") if not isinstance(v, gp.Line)]
    printed, main = inspect_screen(regions, data, p)
    solid = s.union_all(main, grid_size=1e-6)
    assert solid.equals(expected), ("plotted pixels", solid.symmetric_difference(expected).area)
    yy, xx = np.indices(p.shape)
    assert np.array_equal(s.contains_xy(solid, 64 - LEFT - (xx + 0.5) * DX, TOP + (yy + 0.5) * DY), p)
    assert not np.array_equal(p, p[:, ::-1])
    assert abs(p.sum() * DX * DY - solid.area) < 1e-6
    pix = pattern()[0]
    # Source rows/columns, end exclusive. Check the retained expression, not
    # just overall ink area: the legs may be clipped by the circular frame.
    face = int(p[73:107, 59:110].sum())
    eyes = int(p[74:90, 65:106].sum())
    assert face >= 900 and eyes >= 308, "face lost to label or hole clearances"
    ii, jj = np.nonzero(pix)
    clips = [int(np.count_nonzero(TOP + DY * ii < 0)), int(np.count_nonzero(LEFT + DX * (jj + 1) > 64))]
    assert not any(clips)
    tree = s.STRtree(printed)
    ix = tree.query(printed, predicate="dwithin", distance=1)
    closest = min(printed[u].distance(printed[v]) for u, v in zip(*ix) if u < v)
    assert closest > 0.17 and abs(closest - (STEP - SIDE) * 2**0.5) < 1e-7 and SIDE >= 0.2
    tones = s.union_all(printed, grid_size=1e-6)
    assert tones.distance(solid) > 0.18
    assert tones.bounds[0] < 7 and tones.bounds[1] < 11 and tones.bounds[2] > 57 and tones.bounds[3] > 56
    assert tones.disjoint(s.union_all([s.box(*b) for b in runs(~pattern()[1])], grid_size=1e-6))
    art = solid | tones
    distances = {n: round(art.distance(s.box(*b)), 5) for n, b in data["boxes"].items()}
    assert min(distances.values()) >= GAP and text.distance(art) >= GAP
    assert all(s.Point(q).distance(art) > 3.44 for q in MOUNTS.values()) and geometry()[-1].buffer(
        -0.389
    ).covers(art)
    return (
        text,
        strokes,
        dict(
            source_sha256=INPUT,
            pitch_mm=[DX, DY],
            physical_rear_origin_mm=[LEFT, TOP],
            anchor_mm=[LEFT, BOTTOM],
            image_center_mm=[round(LEFT + 75 * DX, 6), round(TOP + 88 * DY, 6)],
            shift_left_mm=SHIFT_LEFT,
            face_ink_pixels=face,
            eye_region_ink_pixels=eyes,
            source_pixels_past_top_right=clips,
            ink_pixels=int(p.sum()),
            art_area_mm2=round(art.area, 4),
            bounds_mm=list(art.bounds),
            rectangles=len(rr),
            halftone_dots=len(printed),
            screen_shape="square",
            square_side_mm=SIDE,
            row_step_mm=STEP,
            row_repeat_mm=2 * STEP,
            screen_bounds_mm=list(tones.bounds),
            uninterrupted_density_pct=round(100 * SIDE**2 / (2 * STEP**2), 5),
            minimum_dot_gap_mm=round(closest, 5),
            minimum_dot_to_solid_mm=round(tones.distance(solid), 5),
            glyph_windows=len(distances),
            nearest_box_mm=min(distances.values()),
            nearest_letter_mm=round(art.distance(text), 5),
            art_to_label_boxes_mm=distances,
        ),
    )


if __name__ == "__main__":
    if sys.argv[1] == "measure":
        d, text, strokes = measurements(Path(sys.argv[2]))
        print(json.dumps(d, sort_keys=True, indent=2))
    else:
        d = Path(sys.argv[1])
        report = check(d)[2]
        (d / "artwork.json").write_text(json.dumps(report, indent=2) + "\n")
        print({k: v for k, v in report.items() if not isinstance(v, dict)})
