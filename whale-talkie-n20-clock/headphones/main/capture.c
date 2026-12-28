#include "board.h"
#include "capture.h"
#include "driver/gpio.h"
#include "driver/i2s_pdm.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <stdatomic.h>
#include <fcntl.h>
#include <unistd.h>

static atomic_bool inhibit;
static bool continuous; // RX task only; never persisted

bool media_blocked(void) {
    return capture_active(board_pressed(),atomic_load(&inhibit));
}

static session_t snapshot(void) {
    uint32_t edge=button_edges();
    return (session_t){board_pressed(),continuous,edge};
}

static void status(gpio_num_t color) {
    ESP_ERROR_CHECK(gpio_set_level(RED,color!=RED));
    ESP_ERROR_CHECK(gpio_set_level(GREEN,color!=GREEN));
    ESP_ERROR_CHECK(gpio_set_level(BLUE,color!=BLUE));
}

static bool poll_mode(void) {
    static command_t parser;
    char ch;
    for (unsigned i=0;i<32 && read(STDIN_FILENO,&ch,1)==1;i++) {
        bool next=command(&parser,ch,continuous,board_ms());
        if (next!=continuous) return next;
    }
    return continuous;
}

static i2s_chan_handle_t open_rx(void) {
    i2s_chan_config_t ch=I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0,I2S_ROLE_MASTER);
    ch.dma_frame_num=80;
    ch.dma_desc_num=3;
    i2s_pdm_rx_config_t cfg={
        .clk_cfg=I2S_PDM_RX_CLK_DEFAULT_CONFIG(16000),
        .slot_cfg=I2S_PDM_RX_SLOT_PCM_FMT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_16BIT,I2S_SLOT_MODE_STEREO),
        .gpio_cfg={.clk=GPIO_NUM_32,.din=GPIO_NUM_34},
    };
    cfg.clk_cfg.dn_sample_mode=I2S_PDM_DSR_16S;
    cfg.slot_cfg.slot_mask=I2S_PDM_SLOT_BOTH;
    i2s_chan_handle_t rx=NULL;
    if (i2s_new_channel(&ch,NULL,&rx)!=ESP_OK) return NULL;
    if (i2s_channel_init_pdm_rx_mode(rx,&cfg)!=ESP_OK) {
        i2s_del_channel(rx);
        return NULL;
    }
    return rx;
}

void capture(void *arg) {
    (void)arg;
    ESP_ERROR_CHECK(fcntl(STDIN_FILENO,F_SETFL,O_NONBLOCK)<0 ? ESP_FAIL : ESP_OK);
    status(BLUE);
    ESP_LOGI("mic","PTT only; listen + Enter for continuous, ! to cancel");
    i2s_chan_handle_t rx=NULL;
    session_t start={0};
    peaks_t peak={0};
    uint32_t report=0, last=0;
    bool running=false;
    for (;;) {
        bool next=poll_mode();
        if (next!=continuous) {
            atomic_store(&inhibit,true);
            invalidate();
            ESP_ERROR_CHECK(gpio_set_level(REQUEST,next));
            continuous=next;
        }
        session_t now=snapshot();
        if (rx && !current(start,now)) {
            if (i2s_channel_disable(rx)!=ESP_OK) break;
            running=false;
            if (i2s_del_channel(rx)!=ESP_OK) break;
            rx=NULL; // discard the entire DMA queue, not just the last read
            peak=(peaks_t){0};
        }
        if (!capture_active(now.pressed,now.continuous)) {
            if (atomic_load(&inhibit)) {
                status(BLUE);
                invalidate();
                atomic_store(&inhibit,false);
                ESP_LOGI("mic","idle; PTT only");
            }
            vTaskDelay(pdMS_TO_TICKS(5));
            continue;
        }
        if (!rx) {
            atomic_store(&inhibit,true);
            invalidate();
            start=now;
            vTaskDelay(pdMS_TO_TICKS(15)); // reject short presses, not optical proof
            if (!current(start,snapshot())) continue;
            rx=open_rx();
            if (!rx) break;
            if (!current(start,snapshot())) {
                if (i2s_del_channel(rx)!=ESP_OK) break;
                rx=NULL;
                continue;
            }
            status(continuous ? RED : GREEN);
            ESP_LOGI("mic","%s request",continuous ? "continuous" : "PTT");
            if (i2s_channel_enable(rx)!=ESP_OK) break;
            running=true;
            report=last=board_ms();
        }
        int16_t pcm[160];
        size_t bytes=0;
        esp_err_t err=i2s_channel_read(rx,pcm,sizeof pcm,&bytes,15);
        uint32_t ms=board_ms();
        bool valid=err==ESP_OK && bytes==sizeof pcm &&
                   meter(&peak,start,snapshot(),pcm,bytes,last,ms);
        volatile int16_t *wipe=pcm;
        for (size_t i=0;i<sizeof pcm/sizeof *pcm;i++) wipe[i]=0;
        last=ms;
        if (!current(start,snapshot())) continue;
        if (!valid) break;
        if (ms-report>=500) {
            ESP_LOGI("mic","slot peaks %u %u",peak.slot[0],peak.slot[1]);
            peak=(peaks_t){0};
            report=ms;
        }
    }
    invalidate();
    atomic_store(&inhibit,true);
    gpio_set_level(REQUEST,0);
    if (running) i2s_channel_disable(rx);
    if (rx) i2s_del_channel(rx);
    status(GPIO_NUM_NC);
    ESP_LOGE("mic","RX fault; media inhibited until reboot");
    vTaskDelete(NULL);
}
