#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=${OUT:-"$PWD/../out"}
mkdir -p "$out"
out=$(cd "$out" && pwd)
if [[ -n ${ZIG:-} ]]; then cc=("$ZIG" cc); else cc=("${CC:-cc}"); fi
flags=(-std=c11 -O2 -DNDEBUG -Wall -Wextra -Werror)
"${cc[@]}" "${flags[@]}" test_stream.c -o "$out/test_stream"
"$out/test_stream"
"${cc[@]}" "${flags[@]}" test_clock.c -o "$out/test_clock"
"$out/test_clock"
"${cc[@]}" "${flags[@]}" test_dac.c main/dac.c -o "$out/test_dac"
"$out/test_dac"
"${cc[@]}" "${flags[@]}" test_capture.c -o "$out/test_capture"
"$out/test_capture"
# The N20 switch has no I2C address; GPIO33 is physically open.
if grep -En 'GPIO_NUM_33|RESET_N|dac_reset|amp_(enable|read|write)|AMP_SD' main/*.[ch]; then
    echo 'legacy audio control in N20' >&2
    exit 1
fi
grep -Eq '^#define HP_CONNECT GPIO_NUM_4$' main/board.c
grep -Fq '.device_address=WM8904_ADDR' main/board.c
# Do not let the I2S driver connect an already occupied APLL to U5
# before we know the actual source rate and divider settings.
grep -Fq '.mclk=I2S_GPIO_UNUSED' main/board.c
grep -Fq 'clk_src=I2S_CLK_SRC_APLL' main/board.c
grep -Fq 'mclk_multiple=I2S_MCLK_MULTIPLE_192' main/board.c
grep -Fq 'esp_clock_output_start(CLKOUT_SIG_APLL,GPIO_NUM_0,' main/board.c
if grep -En 'CLKOUT_SIG_I2S1|I2S_MCLK_MULTIPLE_256' main/board.c; then exit 1; fi
if grep -n 'I2S_CLK_SRC_APLL' main/capture.c; then exit 1; fi
if [[ ${1:-} == link ]]; then
    export IDF_TARGET=esp32 IDF_COMPONENT_MANAGER=0
    idf.py -B "$out/build" -D SDKCONFIG="$out/sdkconfig" build
    # Use the installed IDF divider implementation with its host-compatible
    # silent assertions, not a reimplementation of the approximation.
    hal="$IDF_PATH/components/hal"
    "${cc[@]}" "${flags[@]}" -DIDF_DIVIDER -DBOOTLOADER_BUILD=1 -I"$out/build/config" \
        -I"$hal/include" -I"$hal/platform_port/include" test_clock.c "$hal/hal_utils.c" -o "$out/test_divider"
    "$out/test_divider"
    elf="$out/build/n20_hp.elf"
    xtensa-esp32-elf-nm "$elf" > "$out/nm.txt"
    grep -aFq "whale-talkie N20" "$out/build/n20_hp.bin"
    for sym in capture i2s_channel_read i2s_channel_init_pdm_rx_mode pcm event output esp_a2d_sink_init esp_a2d_sink_register_data_callback dac_quiesce clocks_start clocks_ok clocks_stop esp_clock_output_start i2s_channel_preload_data pcnt_unit_get_count dac_start dac_ok dac_connect dac_stop hp_connect hp_disconnect dac_read dac_write i2s_channel_write i2c_master_transmit_receive; do
        grep -E " [Tt] $sym$" "$out/nm.txt"
    done
    for sym in silence invalidate gpio_set_level; do
        grep -E "^400[89].... [Tt] $sym$" "$out/nm.txt"
    done
    # This toolchain sometimes renders flash text as literal words with .xt.prop.
    # Drop only that metadata on an inspection copy, not on the linked image.
    xtensa-esp32-elf-objcopy --remove-section=.xt.prop "$elf" "$out/inspect.elf"
    for sym in silence invalidate hp_connect clocks_start clocks_stop release_tx dac_start dac_stop board_init; do
        xtensa-esp32-elf-objdump -d --disassemble="$sym" "$out/inspect.elf" > "$out/$sym.asm"
    done
    grep -Fq '<invalidate>' "$out/silence.asm"
    grep -Fq '<gpio_set_level>' "$out/invalidate.asm"
    grep -Eq 'movi(\.n)?[[:space:]]+a11, 0$' "$out/invalidate.asm"
    grep -Eq 'movi(\.n)?[[:space:]]+a10, 4$' "$out/invalidate.asm"
    test "$(grep -Fc '<dac_guard>' "$out/hp_connect.asm")" -eq 2
    test "$(grep -Fc '<gpio_set_level>' "$out/hp_connect.asm")" -eq 2
    # Check linked calls, including calls through literals (callx8).
    ordered() {
        local asm="$1" prev=0 sym row
        shift
        for sym; do
            row=$(grep -nm1 "<$sym>" "$out/$asm.asm" | cut -d: -f1)
            if ((row<=prev)); then echo "unexpected order: $asm -> $sym" >&2; return 1; fi
            prev=$row
        done
    }
    ordered board_init hp_disconnect dac_quiesce pcnt_new_channel
    ordered dac_start hp_disconnect prepare_clock clocks_start live clocked wr
    ordered clocks_start i2s_channel_init_std_mode plan_matches i2s_channel_preload_data esp_clock_output_start gpio_input_enable i2s_channel_enable board_tx
    # Xtensa windowed call: arguments 1 and 2 are selector 6 and GPIO0.
    route=$(grep -B2 -F '<esp_clock_output_start>' "$out/clocks_start.asm")
    grep -Eq 'movi(\.n)?[[:space:]]+a10, 6$' <<< "$route"
    grep -Eq 'movi(\.n)?[[:space:]]+a11, 0$' <<< "$route"
    ordered dac_stop dac_quiesce clocks_stop
    ordered clocks_stop i2s_channel_disable release_tx
    ordered release_tx gpio_reset_pin esp_clock_output_stop i2s_del_channel
    sha256sum "$out/build/n20_hp.bin"
fi
