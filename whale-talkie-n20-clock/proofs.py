"""Render only the native KiCad vector exports. SVG units are millimetres."""

from pathlib import Path
import sys, re
import pymupdf as pdf
from PIL import Image, ImageChops

d = Path(sys.argv[1])
scale = 72 / 25.4
for name in ("front", "rear", "assembly"):
    path = d / (name + ".svg")
    page_width = float(re.search('width="([0-9.]+)mm"', path.read_text())[1])
    x = page_width - 132 if name == "rear" else 132
    with pdf.open(path) as doc:
        clip = pdf.Rect(x - 31, 51, x + 31, 113) * pdf.Matrix(scale, scale)
        doc[0].get_pixmap(matrix=pdf.Matrix(9, 9), clip=clip).save(d / (name + ".png"))
    with Image.open(d / (name + ".png")) as im:
        box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
        assert box and min(box[0], box[1], im.width - box[2], im.height - box[3]) > 6, box
        assert box[2] - box[0] > 1350 and box[3] - box[1] > 1450, box
        print(name, im.size, box)
with pdf.open(d / "schematic.pdf") as doc:
    assert len(doc) == 1
    doc[0].get_pixmap(matrix=pdf.Matrix(1.5, 1.5)).save(d / "schematic.png")
