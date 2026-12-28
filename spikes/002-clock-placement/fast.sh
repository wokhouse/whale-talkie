#!/usr/bin/env bash
set -euo pipefail
here=$PWD
src=$here/$1
out=$here/$2
mkdir -p "$out"
cp control/{talk.kicad_sch,nets.xml,sym-lib-table,Talk.kicad_sym} "$out/"
cd "$out"
"$PYTHON" "$src/board.py" "$PWD" "${3:-tracks}"
kicad-cli pcb drc --all-track-errors --refill-zones --save-board --schematic-parity --severity-all --exit-code-violations --format json -o drc.json talk.kicad_pcb
mkdir -p plots
kicad-cli pcb export gerbers --no-protel-ext --precision 6 --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts --check-zones -o plots/ talk.kicad_pcb >/dev/null
kicad-cli pcb export drill --format excellon --excellon-separate-th -o plots/ talk.kicad_pcb >/dev/null
if [[ $3 == lettering ]]; then "$PYTHON" "$src/artwork.py" measure "$PWD" > "$src/windows.json"; fi
"$PYTHON" "$src/return_check.py" "$PWD" > returns.json
