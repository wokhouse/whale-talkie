#!/usr/bin/env bash
# Rebuild into an empty directory, not over the design or prior outputs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${TMPDIR:?use a private scratch directory}"
PYTHON=${PYTHON:-"$HOME/venvs/kicad-mcp/bin/python"}
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
if [[ $# -gt 0 ]]; then mkdir "$1"; out=$(realpath "$1"); else out=$(mktemp -d "$TMPDIR/talk.XXXXXXXX"); fi
printf 'Review directory: %s\n' "$out"
cd "$out"
"$PYTHON" "$here/schematic.py" "$out"
kicad-cli sch export netlist --format kicadxml -o nets.xml talk.kicad_sch
"$PYTHON" "$here/board.py" "$out" routed
kicad-cli sch erc --severity-all --exit-code-violations --format json -o erc.json talk.kicad_sch
check(){ kicad-cli pcb drc --all-track-errors --refill-zones --save-board --schematic-parity --severity-all --exit-code-violations --format json -o drc.json talk.kicad_pcb; }
check
cp talk.kicad_pcb first.save
check
cmp first.save talk.kicad_pcb
rm first.save
mkdir plots
kicad-cli sch export pdf --exclude-pdf-metadata -o schematic.pdf talk.kicad_sch
kicad-cli pcb export gerbers --no-protel-ext --precision 6 --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts --check-zones -o plots/ talk.kicad_pcb
kicad-cli pcb export drill --format excellon --excellon-separate-th -o plots/ talk.kicad_pcb
kicad-cli pcb export pos --format csv --units mm --exclude-dnp -o positions.csv talk.kicad_pcb
"$PYTHON" "$here/verify.py" "$out"
"$PYTHON" "$here/legend.py" "$out"
"$PYTHON" "$here/measure.py" "$out"
"$PYTHON" "$here/test_privacy.py" "$out" > privacy.json
"$PYTHON" "$here/check_audio.py" "$out"
"$PYTHON" -B "$here/return_check.py" "$out" > returns.json
kicad-cli pcb export svg --mode-single -l F.Mask,F.Silkscreen,Edge.Cuts --page-size-mode 1 --exclude-drawing-sheet -o front.svg talk.kicad_pcb
kicad-cli pcb export svg --mode-single -l B.Mask,B.Silkscreen,Edge.Cuts --page-size-mode 1 --exclude-drawing-sheet --mirror -o rear.svg talk.kicad_pcb
"$PYTHON" "$here/rim.py" "$out"
"$PYTHON" "$here/test_leads.py" "$out" > wire-relief.json
"$PYTHON" "$here/test_radial.py" "$out" > radial.json
"$PYTHON" "$here/packer.py" "$out" > packing.json
"$PYTHON" "$here/interface.py" "$out"
kicad-cli pcb export svg --mode-single --exclude-drawing-sheet --page-size-mode 1 -l F.Fab,F.Mask,User.Drawings,Edge.Cuts -o assembly.svg talk.kicad_pcb
"$PYTHON" -B "$here/proofs.py" "$out"
if [[ -f "$here/talk.kicad_pcb" ]]; then
    for file in talk.kicad_pcb talk.kicad_sch talk.kicad_pro checks.json BOM.csv positions.csv legend.json artwork.json rim.json packing.json wire-relief.json privacy.json returns.json; do cmp "$file" "$here/$file"; done
fi
printf 'Verified: %s\n' "$out"
