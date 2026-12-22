#include "audio_cue.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bsp/esp-bsp.h"
#include "esp_codec_dev.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static const char *TAG = "tab5_audio";
static esp_codec_dev_handle_t s_spk;
static esp_codec_dev_handle_t s_mic;
static SemaphoreHandle_t s_lock;
static bool s_ready = false;
static volatile bool s_record_stop = false;

#define AUDIO_RATE 48000
#define AUDIO_BITS 16
#define AUDIO_CH 1

static void write_wav_header(unsigned char *hdr, int pcm_bytes)
{
    int rate = AUDIO_RATE;
    int bytes_per_sec = rate * AUDIO_CH * (AUDIO_BITS / 8);
    memcpy(hdr + 0, "RIFF", 4);
    int chunk = 36 + pcm_bytes;
    hdr[4] = (unsigned char)(chunk);
    hdr[5] = (unsigned char)(chunk >> 8);
    hdr[6] = (unsigned char)(chunk >> 16);
    hdr[7] = (unsigned char)(chunk >> 24);
    memcpy(hdr + 8, "WAVEfmt ", 8);
    hdr[16] = 16;
    hdr[20] = 1;
    hdr[22] = AUDIO_CH;
    hdr[24] = (unsigned char)(rate);
    hdr[25] = (unsigned char)(rate >> 8);
    hdr[26] = (unsigned char)(rate >> 16);
    hdr[27] = (unsigned char)(rate >> 24);
    hdr[28] = (unsigned char)(bytes_per_sec);
    hdr[29] = (unsigned char)(bytes_per_sec >> 8);
    hdr[30] = (unsigned char)(bytes_per_sec >> 16);
    hdr[31] = (unsigned char)(bytes_per_sec >> 24);
    hdr[32] = (unsigned char)(AUDIO_CH * AUDIO_BITS / 8);
    hdr[34] = AUDIO_BITS;
    memcpy(hdr + 36, "data", 4);
    hdr[40] = (unsigned char)(pcm_bytes);
    hdr[41] = (unsigned char)(pcm_bytes >> 8);
    hdr[42] = (unsigned char)(pcm_bytes >> 16);
    hdr[43] = (unsigned char)(pcm_bytes >> 24);
}

static bool open_codec(esp_codec_dev_handle_t dev)
{
    if (dev == NULL) {
        return false;
    }
    esp_codec_dev_sample_info_t fs = {
        .bits_per_sample = AUDIO_BITS,
        .channel = AUDIO_CH,
        .channel_mask = 0,
        .sample_rate = AUDIO_RATE,
        .mclk_multiple = 0,
    };
    return esp_codec_dev_open(dev, &fs) == ESP_CODEC_DEV_OK;
}

void audio_cue_init(void)
{
    if (s_ready) {
        return;
    }
    s_lock = xSemaphoreCreateMutex();
    s_spk = bsp_audio_codec_speaker_init();
    s_mic = bsp_audio_codec_microphone_init();
    if (s_spk != NULL) {
        esp_codec_dev_set_out_vol(s_spk, 70);
    }
    s_ready = s_spk != NULL;
    ESP_LOGI(TAG, "audio ready speaker=%d mic=%d", s_spk != NULL, s_mic != NULL);
}

static void play_pcm(const int16_t *pcm, int samples)
{
    if (!s_ready || s_spk == NULL || pcm == NULL || samples <= 0) {
        return;
    }
    if (s_lock != NULL) {
        xSemaphoreTake(s_lock, portMAX_DELAY);
    }
    if (open_codec(s_spk)) {
        esp_codec_dev_write(s_spk, (void *)pcm, samples * (int)sizeof(int16_t));
        esp_codec_dev_close(s_spk);
    }
    if (s_lock != NULL) {
        xSemaphoreGive(s_lock);
    }
}

void audio_play_completion(void)
{
    const int samples = AUDIO_RATE / 5;
    int16_t *pcm = heap_caps_malloc((size_t)samples * sizeof(int16_t), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (pcm == NULL) {
        pcm = malloc((size_t)samples * sizeof(int16_t));
    }
    if (pcm == NULL) {
        return;
    }
    for (int i = 0; i < samples; i++) {
        float t = (float)i / (float)AUDIO_RATE;
        float freq = (i < samples / 2) ? 880.0f : 1174.0f;
        float env = 1.0f;
        if (i < 200) {
            env = (float)i / 200.0f;
        } else if (i > samples - 400) {
            env = (float)(samples - i) / 400.0f;
        }
        pcm[i] = (int16_t)(sinf(2.0f * 3.1415926f * freq * t) * 12000.0f * env);
    }
    play_pcm(pcm, samples);
    free(pcm);
}

void audio_announce_completion(const char *title)
{
    /* Later this will speak: "<title> 已完成". For now play the completion cue. */
    char spoken[96];
    spoken[0] = '\0';
    if (title != NULL && title[0] != '\0') {
        snprintf(spoken, sizeof(spoken), "%s 已完成", title);
    } else {
        snprintf(spoken, sizeof(spoken), "已完成");
    }
    ESP_LOGI(TAG, "completion announce reserved: %s", spoken);
}

void audio_play_wav(const unsigned char *data, int len)
{
    if (data == NULL || len < 44) {
        return;
    }
    int offset = 44;
    if (memcmp(data, "RIFF", 4) != 0) {
        offset = 0;
    }
    int pcm_bytes = len - offset;
    if (pcm_bytes < 2) {
        return;
    }
    play_pcm((const int16_t *)(data + offset), pcm_bytes / 2);
}

void audio_record_prepare(void)
{
    s_record_stop = false;
}

void audio_record_stop(void)
{
    s_record_stop = true;
}

int audio_record_wav(unsigned char *out, int cap, int seconds)
{
    if (out == NULL || cap < 44 + AUDIO_RATE || s_mic == NULL || seconds <= 0) {
        return 0;
    }
    int max_pcm = seconds * AUDIO_RATE * AUDIO_CH * (AUDIO_BITS / 8);
    if (44 + max_pcm > cap) {
        max_pcm = cap - 44;
    }
    const int chunk = AUDIO_RATE * AUDIO_CH * (AUDIO_BITS / 8) / 20;
    if (s_record_stop) {
        return 0;
    }
    if (s_lock != NULL) {
        xSemaphoreTake(s_lock, portMAX_DELAY);
    }
    int pcm_bytes = 0;
    if (open_codec(s_mic)) {
        esp_codec_dev_set_in_gain(s_mic, 36.0);
        ESP_LOGI(TAG, "mic recording start");
        while (!s_record_stop && pcm_bytes + chunk <= max_pcm) {
            int rc = esp_codec_dev_read(s_mic, out + 44 + pcm_bytes, chunk);
            if (rc != ESP_CODEC_DEV_OK) {
                break;
            }
            pcm_bytes += chunk;
        }
        esp_codec_dev_close(s_mic);
        ESP_LOGI(TAG, "mic recording stop bytes=%d", pcm_bytes);
        if (pcm_bytes > 0) {
            write_wav_header(out, pcm_bytes);
        }
    }
    if (s_lock != NULL) {
        xSemaphoreGive(s_lock);
    }
    return pcm_bytes > 0 ? 44 + pcm_bytes : 0;
}
