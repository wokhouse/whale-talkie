#include <string.h>
#include "board.h"
#include "dac.h"
#include "stream.h"
#include "esp_a2dp_api.h"
#include "esp_bt.h"
#include "esp_bt_main.h"
#include "esp_gap_bt_api.h"
#include "esp_log.h"
#include "nvs_flash.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#define TAG "n20"
typedef struct {
    uint32_t epoch, stamp, len;
    uint8_t data[512];
} block_t;
static QueueHandle_t fifo;
static portMUX_TYPE lock=portMUX_INITIALIZER_UNLOCKED;
static bool connected, playing, accepting;
static unsigned rate;
static uint32_t armed; // published under lock; only the owner writes

bool dac_guard(void) {
    return board_edges()==armed && board_jack()==1 && !media_blocked();
}

// Bluedroid owns the pointer. One ticket per callback, including split blocks.
static void pcm(const uint8_t *data,uint32_t len) {
    if (!data || !len || len%4) { invalidate(); return; }
    block_t b;
    portENTER_CRITICAL(&lock);
    bool take=accepting;
    b.epoch=armed;
    portEXIT_CRITICAL(&lock);
    if (!take) return;
    b.stamp=board_ms();
    while (len && b.epoch==board_edges()) {
        b.len=len>sizeof b.data ? sizeof b.data : len;
        memcpy(b.data,data,b.len);
        if (xQueueSend(fifo,&b,0)!=pdTRUE) {
            invalidate(); // discontinuity: mute, discard DMA, require a new arm
            break;
        }
        data+=b.len;
        len-=b.len;
    }
}

static void event(esp_a2d_cb_event_t e,esp_a2d_cb_param_t *p) {
    if (e!=ESP_A2D_PROF_STATE_EVT && e!=ESP_A2D_CONNECTION_STATE_EVT &&
        e!=ESP_A2D_AUDIO_CFG_EVT && e!=ESP_A2D_AUDIO_STATE_EVT) return;
    portENTER_CRITICAL(&lock);
    invalidate(); // physical disconnect before any state change, including reconfiguration
    accepting=false;
    if (e==ESP_A2D_PROF_STATE_EVT) {
        connected=playing=false;
        rate=0;
        portEXIT_CRITICAL(&lock);
        if (p->a2d_prof_stat.init_state!=ESP_A2D_INIT_SUCCESS) return;
        ESP_ERROR_CHECK(esp_bt_gap_set_scan_mode(ESP_BT_CONNECTABLE,ESP_BT_GENERAL_DISCOVERABLE));
        ESP_LOGI(TAG,"discoverable");
        return;
    }
    switch (e) {
    case ESP_A2D_CONNECTION_STATE_EVT:
        connected=p->conn_stat.state==ESP_A2D_CONNECTION_STATE_CONNECTED;
        // Configuration may arrive before CONNECTED.
        if (!connected) { playing=false; rate=0; }
        break;
    case ESP_A2D_AUDIO_CFG_EVT: {
        const esp_a2d_mcc_t *m=&p->audio_cfg.mcc;
        rate=m->type==ESP_A2D_MCT_SBC ?
            sbc_rate(m->cie.sbc_info.samp_freq,m->cie.sbc_info.ch_mode) : 0;
        break;
    }
    case ESP_A2D_AUDIO_STATE_EVT:
        playing=p->audio_stat.state==ESP_A2D_AUDIO_STATE_STARTED;
        break;
    default:
        portEXIT_CRITICAL(&lock);
        return;
    }
    unsigned hz=rate;
    bool active=connected && playing;
    portEXIT_CRITICAL(&lock);
    ESP_LOGI(TAG,"event %d, active %d, stereo Hz %u",e,active,hz);
}

static void output(void *arg) {
    (void)arg;
    gate_t gate={0};
    static int32_t slots[256];
    block_t b;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(5));
        portENTER_CRITICAL(&lock);
        armed=board_edges();
        unsigned hz=rate;
        bool enabled=connected && playing && hz;
        portEXIT_CRITICAL(&lock);
        if (!ready(&gate,board_ms(),board_jack(),media_blocked(),armed,enabled)) continue;
        bool ok=dac_start(hz);
        bool tx_fault=false;
        unsigned fade=0;
        xQueueReset(fifo);
        if (ok) ok=dac_connect(); // one guarded physical release after ready
        uint32_t checked=board_ms();
        portENTER_CRITICAL(&lock);
        accepting=ok && dac_guard();
        portEXIT_CRITICAL(&lock);
        while (ok && dac_guard()) {
            if (board_ms()-checked>=50) {
                ok=dac_ok();
                checked=board_ms();
                if (!ok) break;
            }
            if (!xQueueReceive(fifo,&b,pdMS_TO_TICKS(10))) continue;
            if (b.epoch!=armed) continue; // old producer racing a queue reset
            if (!fresh(b.epoch,armed,b.stamp,board_ms())) { invalidate(); break; }
            if (!dac_guard()) break;
            if (!convert(slots,256,b.data,b.len,hz,&fade)) {
                invalidate();
                tx_fault=true;
                break;
            }
            if (!dac_guard()) break;
            if (!board_tx(slots,b.len/2)) {
                invalidate();
                tx_fault=true;
                break;
            }
        }
        invalidate();
        portENTER_CRITICAL(&lock);
        accepting=false;
        portEXIT_CRITICAL(&lock);
        gate.tracking=false;
        if (!dac_stop() || tx_fault) break;
    }
    invalidate();
    ESP_LOGE(TAG,"output fault latched; inspect before reboot");
    vTaskDelete(NULL);
}

void app_main(void) {
    ESP_ERROR_CHECK(board_init()?ESP_OK:ESP_FAIL);
    ESP_ERROR_CHECK(nvs_flash_init()); // never erase bonds automatically
    ESP_ERROR_CHECK(esp_bt_controller_mem_release(ESP_BT_MODE_BLE));
    esp_bt_controller_config_t cfg=BT_CONTROLLER_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_bt_controller_init(&cfg));
    ESP_ERROR_CHECK(esp_bt_controller_enable(ESP_BT_MODE_CLASSIC_BT));
    esp_bluedroid_config_t host=BT_BLUEDROID_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_bluedroid_init_with_cfg(&host));
    ESP_ERROR_CHECK(esp_bluedroid_enable());
    fifo=xQueueCreate(24,sizeof(block_t));
    ESP_ERROR_CHECK(fifo?ESP_OK:ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreate(output,"hp",4608,NULL,8,NULL)==pdPASS?ESP_OK:ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreate(capture,"mic",4096,NULL,9,NULL)==pdPASS?ESP_OK:ESP_ERR_NO_MEM);
    uint8_t cap=ESP_BT_IO_CAP_NONE;
    ESP_ERROR_CHECK(esp_bt_gap_set_security_param(ESP_BT_SP_IOCAP_MODE,&cap,sizeof cap));
    ESP_ERROR_CHECK(esp_bt_gap_set_device_name("whale-talkie N20"));
    ESP_ERROR_CHECK(esp_a2d_register_callback(event));
    ESP_ERROR_CHECK(esp_a2d_sink_init());
    ESP_ERROR_CHECK(esp_a2d_sink_register_data_callback(pcm));
}
