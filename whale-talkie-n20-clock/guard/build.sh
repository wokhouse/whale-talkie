#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
root=$(cd .. && pwd -P)
tools=$root/guard-tools
out=$root/guard-build
mkdir -p "$tools" "$out"
export TMPDIR=$out
if [[ ${1:-} == --fetch ]]; then
  (cd "$tools" && apt download gcc-avr binutils-avr avr-libc libmpc3 libmpfr6 &&
    for f in *.deb; do dpkg-deb -x "$f" .; done)
fi
export PATH="$tools/usr/bin:$PATH"
export LD_LIBRARY_PATH="$tools/usr/lib/$(uname -m)-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cc=(cc)
if ! command -v cc >/dev/null; then
  cc=(uv run --offline --no-project --with ziglang python -m ziglang cc)
fi
flags=(-std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic)
"${cc[@]}" "${flags[@]}" -O2 -DNDEBUG test.c -o "$out/test"
"$out/test"
avr-gcc -dumpfullversion
avr-gcc "${flags[@]}" -Os -mmcu=attiny202 main.c -o "$out/guard.elf"
cd "$out"
avr-size guard.elf
avr-objcopy -O ihex -j .text -j .data guard.elf guard.hex
avr-objcopy -O binary -j .text -j .data guard.elf flash.bin
avr-objcopy -I ihex -O binary guard.hex check.bin
cmp flash.bin check.bin
test -s flash.bin && test "$(wc -c < flash.bin)" -le 2048 || exit 1
sha256sum guard.elf guard.hex
