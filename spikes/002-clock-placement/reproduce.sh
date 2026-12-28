#!/usr/bin/env bash
# Run in a clean work directory even if the checkout is read-only.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
board=$(realpath "${1:-$src/../../whale-talkie-n20-clock}")
mode=${2:-selected}
case "$mode" in selected|fixture|all|search) ;; *) exit 2 ;; esac
export PYTHON=${PYTHON:-$HOME/venvs/kicad-mcp/bin/python}
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
work=$(mktemp -d "${TMPDIR:?private scratch required}/clock-search.XXXXXXXX")
export TMPDIR=$work
printf 'Study directory: %s\n' "$work"
cd "$work"
cp -a "$board" control
cp "$src"/{study.py,evolve.py,readback.py,test_study.py,fast.sh} .
(cd control && sha256sum --quiet --strict -c SHA256SUMS)
"$PYTHON" -B test_study.py
"$PYTHON" -B study.py compare
"$PYTHON" -B study.py tune
if [[ -f $src/results/ortho-search.json ]]; then
    for arm in ortho free; do cmp "$arm/search.json" "$src/results/$arm-search.json"; done
fi
if [[ $mode == search ]]; then exit 0; fi
run_arm() {
    local scripts=$1 build=$2
    bash fast.sh "$scripts" "labels-$build" lettering
    bash "$scripts/review.sh" "$build"
    "$PYTHON" -B readback.py "$build" > "$build.json"
    if [[ -f $src/results/$build.json ]]; then cmp "$build.json" "$src/results/$build.json"; fi
}
"$PYTHON" -B readback.py control > control.json
if [[ $mode != fixture ]]; then
    run_arm stitch selected
    "$PYTHON" -B control/test_border.py selected
    "$PYTHON" -B control/size_check.py selected > size.json
fi
if [[ $mode != selected ]]; then
    run_arm retained fixture
    cmp control/positions.csv fixture/positions.csv
fi
if [[ $mode == all ]]; then
    run_arm tune fixed
    run_arm ortho square
    run_arm free any
    run_arm tilt offaxis
fi
(cd "$board" && sha256sum --quiet --strict -c SHA256SUMS)
printf 'Verified: %s\n' "$work"
