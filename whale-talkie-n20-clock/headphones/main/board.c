#include "board.h"
#include "dac.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/i2s_std.h"
#include "driver/pulse_cnt.h"
#include "soc/clkout_channel.h"
#include "soc/i2s_struct.h"
#include "esp_clk_tree.h"
#include "esp_clock_output.h"
#include "esp_timer.h"
#include "esp_intr_alloc.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdatomic.h>

#if !CONFIG_GPIO_CTRL_FUNC_IN_IRAM
#error GPIO disconnect must be available during flash operations
#endif
#define HP_CONNECT GPIO_NUM_4
#define JACK GPIO_NUM_35
#define PTT_N GPIO_NUM_36
_Static_assert(CLKOUT_CHANNEL1_GPIO==GPIO_NUM_0, "requires original ESP32 CLK_OUT1");
_Static_assert(CLKOUT_SIG_APLL==6 && I2S_MCLK_MULTIPLE_192==192, "check ESP32 clock routing");
static i2s_chan_handle_t tx;
static esp_clock_output_mapping_handle_t pad;
static pcnt_unit_handle_t meter;
static i2c_master_dev_handle_t u5;
static portMUX_TYPE pins=portMUX_INITIALIZER_UNLOCKED;
static _Atomic uint32_t edges, button;
_Static_assert(ATOMIC_INT_LOCK_FREE==2, "ISR requires lock-free word atomics");

// No bus transaction, task scheduling or debounce in the emergency path.
void IRAM_ATTR invalidate(void) {
    portENTER_CRITICAL_ISR(&pins);
    gpio_set_level(HP_CONNECT,0);
    atomic_fetch_add(&edges,1);
    portEXIT_CRITICAL_ISR(&pins);
}
static void IRAM_ATTR silence(void *arg) {
    invalidate();
    if (arg) atomic_fetch_add(&button,1);
}
uint32_t button_edges(void) { return atomic_load(&button); }
uint32_t board_edges(void) { return atomic_load(&edges); }
int board_jack(void) { return gpio_get_level(JACK); }
bool board_pressed(void) { return !gpio_get_level(PTT_N); }
uint32_t board_ms(void) { return (uint32_t)(esp_timer_get_time()/1000); }
// GPIO4 drives both selectors of the TS5A22362. LOW grounds the jack;
// the codec side remains isolated. Only the output task can raise it.
bool hp_disconnect(void) {
    return gpio_set_level(HP_CONNECT,0)==ESP_OK;
}
bool hp_connect(void) {
    portENTER_CRITICAL(&pins);
    bool ok=dac_guard() && gpio_set_level(HP_CONNECT,1)==ESP_OK && dac_guard();
    if (!ok) gpio_set_level(HP_CONNECT,0);
    portEXIT_CRITICAL(&pins);
    return ok;
}
void dac_wait(unsigned ms) {
    int64_t until=esp_timer_get_time()+1000LL*ms;
    while (esp_timer_get_time()<until) vTaskDelay(1);
}
bool dac_read(uint8_t reg,uint16_t *value) {
    uint8_t data[2];
    if (i2c_master_transmit_receive(u5,&reg,1,data,sizeof data,20)!=ESP_OK) return false;
    *value=wm_unpack(data);
    return true;
}
bool dac_write(uint8_t reg,uint16_t value) {
    uint8_t data[3];
    wm_pack(data,reg,value);
    return i2c_master_transmit(u5,data,sizeof data,20)==ESP_OK;
}
bool board_tx(const int32_t *slots,size_t words) {
    size_t sent=0, bytes=words*sizeof *slots;
    return i2s_channel_write(tx,slots,bytes,&sent,40)==ESP_OK && sent==bytes;
}

bool board_init(void) {
    const gpio_config_t inputs={
        .pin_bit_mask=(1ULL<<JACK)|(1ULL<<PTT_N), .mode=GPIO_MODE_INPUT,
        .pull_up_en=GPIO_PULLUP_DISABLE, .pull_down_en=GPIO_PULLDOWN_DISABLE,
        .intr_type=GPIO_INTR_ANYEDGE,
    };
    const gpio_config_t outputs={
        .pin_bit_mask=(1ULL<<HP_CONNECT)|(1ULL<<REQUEST)|
                      (1ULL<<RED)|(1ULL<<GREEN)|(1ULL<<BLUE), .mode=GPIO_MODE_OUTPUT,
        .pull_up_en=GPIO_PULLUP_DISABLE, .pull_down_en=GPIO_PULLDOWN_DISABLE,
        .intr_type=GPIO_INTR_DISABLE,
    };
    if (!hp_disconnect() || gpio_set_level(REQUEST,0)!=ESP_OK || gpio_set_level(RED,1)!=ESP_OK ||
        gpio_set_level(GREEN,1)!=ESP_OK || gpio_set_level(BLUE,1)!=ESP_OK) return false;
    if (gpio_config(&outputs)!=ESP_OK || !hp_disconnect() ||
        gpio_config(&inputs)!=ESP_OK || gpio_install_isr_service(ESP_INTR_FLAG_IRAM)!=ESP_OK ||
        gpio_isr_handler_add(JACK,silence,NULL)!=ESP_OK ||
        gpio_isr_handler_add(PTT_N,silence,&pins)!=ESP_OK) return false;

    i2c_master_bus_handle_t bus;
    const i2c_master_bus_config_t cfg={
        .i2c_port=I2C_NUM_0, .sda_io_num=GPIO_NUM_13, .scl_io_num=GPIO_NUM_14,
        .clk_source=I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt=7,
    };
    const i2c_device_config_t dev={
        .dev_addr_length=I2C_ADDR_BIT_LEN_7, .device_address=WM8904_ADDR, .scl_speed_hz=400000,
    };
    if (i2c_new_master_bus(&cfg,&bus)!=ESP_OK ||
        i2c_master_bus_add_device(bus,&dev,&u5)!=ESP_OK || !dac_quiesce()) return false;

    // After boot strapping, attach PCNT *before* selecting CLK_OUT1:
    // pcnt_new_channel selects GPIO mode. Never remux a running clock.
    const pcnt_unit_config_t unit={.low_limit=-1,.high_limit=32767,.flags.accum_count=true};
    const pcnt_chan_config_t input={.edge_gpio_num=GPIO_NUM_0,.level_gpio_num=-1};
    pcnt_channel_handle_t channel;
    return pcnt_new_unit(&unit,&meter)==ESP_OK && pcnt_new_channel(meter,&input,&channel)==ESP_OK &&
           pcnt_channel_set_edge_action(channel,PCNT_CHANNEL_EDGE_ACTION_INCREASE,
                                        PCNT_CHANNEL_EDGE_ACTION_HOLD)==ESP_OK &&
           pcnt_unit_add_watch_point(meter,unit.high_limit)==ESP_OK && pcnt_unit_enable(meter)==ESP_OK;
}

bool clocks_idle(void) { return !tx && !pad; }

static bool plan_matches(unsigned rate) {
    uint32_t source;
    return esp_clk_tree_src_get_freq_hz(SOC_MOD_CLK_APLL,ESP_CLK_TREE_SRC_FREQ_PRECISION_EXACT,
                                        &source)==ESP_OK &&
           clock_plan_ok(rate,source,I2S1.clkm_conf.clka_en,I2S1.clkm_conf.clkm_div_num,
                         I2S1.clkm_conf.clkm_div_b,I2S1.sample_rate_conf.tx_bck_div_num);
}

// Detach the pin first: stopping CLK_OUT1 restores the I2S0 selector.
// Keep the driver's APLL reference until the external clock is gone.
static bool release_tx(void) {
    if (pad) {
        if (gpio_reset_pin(GPIO_NUM_0)!=ESP_OK || esp_clock_output_stop(pad)!=ESP_OK) return false;
        pad=NULL;
    }
    if (i2s_del_channel(tx)!=ESP_OK) return false;
    tx=NULL;
    return true;
}

bool clocks_stop(void) {
    return tx && i2s_channel_disable(tx)==ESP_OK && release_tx();
}

bool clocks_ok(unsigned rate) {
    if (!tx || !pad || !plan_matches(rate) || pcnt_unit_clear_count(meter)!=ESP_OK) return false;
    int count;
    int64_t start=esp_timer_get_time();
    if (pcnt_unit_start(meter)!=ESP_OK) return false;
    while (esp_timer_get_time()-start<500) { } // interrupts remain enabled
    if (pcnt_unit_stop(meter)!=ESP_OK) return false;
    int64_t elapsed=esp_timer_get_time()-start;
    return pcnt_unit_get_count(meter,&count)==ESP_OK && mclk_window(rate,elapsed,count);
}

bool clocks_start(unsigned rate) {
    // TP5 must be high impedance from boot. The codec has already verified
    // /2. Do not let I2S initialization route an unverified APLL onto GPIO0.
    if (!clocks_idle() || (rate!=44100 && rate!=48000)) return false;
    static const int32_t silence_frame[240*2]={0};
    i2s_chan_config_t ch=I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1,I2S_ROLE_MASTER);
    ch.auto_clear=true;
    ch.dma_frame_num=240;
    ch.dma_desc_num=4;
    i2s_std_config_t audio={
        .clk_cfg=I2S_STD_CLK_DEFAULT_CONFIG(rate),
        .slot_cfg=I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.mclk=I2S_GPIO_UNUSED,.bclk=GPIO_NUM_26,.ws=GPIO_NUM_27,
                   .dout=GPIO_NUM_25,.din=I2S_GPIO_UNUSED},
    };
    audio.clk_cfg.clk_src=I2S_CLK_SRC_APLL;
    audio.clk_cfg.mclk_multiple=I2S_MCLK_MULTIPLE_192;
    if (i2s_new_channel(&ch,&tx,NULL)!=ESP_OK) return false;
    if (i2s_channel_init_std_mode(tx,&audio)!=ESP_OK || !plan_matches(rate)) goto fail;
    // Explicitly fill every descriptor before enabling; require DMA progress
    // on one more silent block before enabling the codec system clock.
    for (unsigned i=0;i<ch.dma_desc_num;i++) {
        size_t loaded=0;
        if (i2s_channel_preload_data(tx,silence_frame,sizeof silence_frame,&loaded)!=ESP_OK ||
            loaded!=sizeof silence_frame) goto fail;
    }
    // CLK_OUT1 sees raw 384fs, not the internal 192fs MCLK. Require a
    // non-null mapping too (IDF v5.5 can return ESP_OK on allocation failure).
    if (esp_clock_output_start(CLKOUT_SIG_APLL,GPIO_NUM_0,&pad)!=ESP_OK || !pad ||
        gpio_input_enable(GPIO_NUM_0)!=ESP_OK || i2s_channel_enable(tx)!=ESP_OK) goto fail;
    if (board_tx(silence_frame,240*2)) return true;
    hp_disconnect();
    clocks_stop();
    return false;
fail:
    hp_disconnect();
    release_tx();
    return false;
}

