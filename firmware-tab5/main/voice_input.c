#include "voice_input.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "audio_cue.h"
#include "bsp/esp-bsp.h"
#include "cJSON.h"
#include "esp_heap_caps.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "live_session_source.h"
#include "conversation_view.h"
#include "session_store.h"
#include "theme.h"

static const char *TAG = "tab5_voice";
static char s_draft[512];
static lv_obj_t *s_draft_label;
static lv_obj_t *s_listen_overlay;
static volatile bool s_busy = false;
static volatile bool s_listening = false;

static void on_listen_done(lv_event_t *e)
{
    (void)e;
    voice_input_finish();
}

static void hide_listen_overlay(void)
{
    if (s_listen_overlay != NULL) {
        lv_obj_delete(s_listen_overlay);
        s_listen_overlay = NULL;
    }
}

static void show_listen_overlay(void)
{
    hide_listen_overlay();
    lv_obj_t *layer = lv_layer_top();
    s_listen_overlay = lv_obj_create(layer);
    lv_obj_set_size(s_listen_overlay, LV_PCT(100), LV_PCT(100));
    lv_obj_set_style_bg_color(s_listen_overlay, lv_color_hex(0x000000), 0);
    lv_obj_set_style_bg_opa(s_listen_overlay, LV_OPA_50, 0);
    lv_obj_set_style_border_width(s_listen_overlay, 0, 0);
    lv_obj_set_style_pad_all(s_listen_overlay, 0, 0);
    lv_obj_clear_flag(s_listen_overlay, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(s_listen_overlay, LV_OBJ_FLAG_CLICKABLE);

    lv_obj_t *card = lv_obj_create(s_listen_overlay);
    lv_obj_set_size(card, 280, 220);
    lv_obj_center(card);
    lv_obj_set_style_bg_color(card, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_radius(card, 16, 0);
    lv_obj_set_style_border_width(card, 0, 0);
    lv_obj_set_style_pad_all(card, 16, 0);
    lv_obj_clear_flag(card, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_flex_flow(card, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(card, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_row(card, 14, 0);

    lv_obj_t *spin = lv_spinner_create(card);
    lv_obj_set_size(spin, 56, 56);
    lv_spinner_set_anim_params(spin, 900, 220);

    lv_obj_t *label = lv_label_create(card);
    lv_label_set_text(label, "正在听…");
    lv_obj_set_style_text_font(label, &font_cjk_18, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(UI_COLOR_TEXT), 0);

    lv_obj_t *btn = lv_button_create(card);
    lv_obj_set_size(btn, 120, 40);
    lv_obj_set_style_radius(btn, 8, 0);
    lv_obj_set_style_bg_color(btn, lv_color_hex(UI_COLOR_ACCENT), 0);
    lv_obj_add_event_cb(btn, on_listen_done, LV_EVENT_CLICKED, NULL);
    lv_obj_t *btn_text = lv_label_create(btn);
    lv_label_set_text(btn_text, "完成");
    lv_obj_set_style_text_font(btn_text, &font_cjk_18, 0);
    lv_obj_set_style_text_color(btn_text, lv_color_hex(0x102018), 0);
    lv_obj_center(btn_text);
}

static void url_encode(const char *src, char *dst, size_t cap)
{
    static const char *hex = "0123456789ABCDEF";
    size_t o = 0;
    for (size_t i = 0; src[i] != '\0' && o + 4 < cap; i++) {
        unsigned char c = (unsigned char)src[i];
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
            c == '-' || c == '_' || c == '.' || c == '~') {
            dst[o++] = (char)c;
        } else {
            dst[o++] = '%';
            dst[o++] = hex[c >> 4];
            dst[o++] = hex[c & 0x0F];
        }
    }
    dst[o] = '\0';
}

static void set_draft_ui(const char *text)
{
    strncpy(s_draft, text ? text : "", sizeof(s_draft) - 1);
    s_draft[sizeof(s_draft) - 1] = '\0';
    if (s_draft_label != NULL) {
        lv_label_set_text(s_draft_label, s_draft[0] ? s_draft : "点说话开始");
    }
}

static bool http_post(const char *path, const char *content_type, const void *body, int body_len,
                      char *resp, int resp_cap)
{
    char url[128];
    snprintf(url, sizeof(url), "http://%s:%d%s", live_session_mac_host(), live_session_mac_port(), path);
    esp_http_client_config_t cfg = {
        .url = url,
        .timeout_ms = 20000,
        .method = HTTP_METHOD_POST,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (client == NULL) {
        return false;
    }
    bool ok = false;
    esp_http_client_set_header(client, "Content-Type", content_type);
    if (esp_http_client_open(client, body_len) == ESP_OK) {
        if (body_len > 0) {
            esp_http_client_write(client, body, body_len);
        }
        int content = esp_http_client_fetch_headers(client);
        (void)content;
        int status = esp_http_client_get_status_code(client);
        int total = 0;
        if (resp != NULL && resp_cap > 1) {
            while (total + 1 < resp_cap) {
                int got = esp_http_client_read(client, resp + total, resp_cap - 1 - total);
                if (got <= 0) {
                    break;
                }
                total += got;
            }
            resp[total] = '\0';
        }
        ok = status == 200;
    }
    esp_http_client_close(client);
    esp_http_client_cleanup(client);
    return ok;
}

static bool http_get_bin(const char *path_and_query, unsigned char *buf, int cap, int *out_len)
{
    char url[320];
    snprintf(url, sizeof(url), "http://%s:%d%s", live_session_mac_host(), live_session_mac_port(), path_and_query);
    esp_http_client_config_t cfg = {
        .url = url,
        .timeout_ms = 20000,
        .buffer_size = 1024,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (client == NULL) {
        return false;
    }
    bool ok = false;
    if (esp_http_client_open(client, 0) == ESP_OK) {
        (void)esp_http_client_fetch_headers(client);
        int status = esp_http_client_get_status_code(client);
        int total = 0;
        if (status == 200) {
            while (total < cap) {
                int got = esp_http_client_read(client, (char *)buf + total, cap - total);
                if (got <= 0) {
                    break;
                }
                total += got;
            }
            *out_len = total;
            ok = total > 44;
        }
    }
    esp_http_client_close(client);
    esp_http_client_cleanup(client);
    return ok;
}

static void speak_text(const char *text)
{
    if (text == NULL || text[0] == '\0') {
        return;
    }
    char encoded[400];
    url_encode(text, encoded, sizeof(encoded));
    char path[440];
    snprintf(path, sizeof(path), "/tab5/tts?text=%s", encoded);
    const int cap = 48000 * 2 * 8;
    unsigned char *wav = heap_caps_malloc((size_t)cap, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (wav == NULL) {
        wav = malloc((size_t)cap);
    }
    if (wav == NULL) {
        return;
    }
    int len = 0;
    if (http_get_bin(path, wav, cap, &len)) {
        audio_play_wav(wav, len);
    }
    free(wav);
}

static void voice_task(void *arg)
{
    (void)arg;
    const int cap = 44 + 48000 * 2 * 12;
    unsigned char *wav = heap_caps_malloc((size_t)cap, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (wav == NULL) {
        wav = malloc((size_t)cap);
    }
    if (wav == NULL) {
        bsp_display_lock(0);
        hide_listen_overlay();
        bsp_display_unlock();
        s_listening = false;
        s_busy = false;
        vTaskDelete(NULL);
        return;
    }

    bsp_display_lock(0);
    set_draft_ui("正在听…");
    if (s_listen_overlay == NULL) {
        show_listen_overlay();
    }
    bsp_display_unlock();

    int n = audio_record_wav(wav, cap, 12);

    bsp_display_lock(0);
    hide_listen_overlay();
    bsp_display_unlock();
    s_listening = false;
    char resp[640] = {0};
    bool ok = n > 44 && http_post("/tab5/voice", "audio/wav", wav, n, resp, sizeof(resp));
    free(wav);

    char text[512] = {0};
    if (ok) {
        cJSON *root = cJSON_Parse(resp);
        if (root != NULL) {
            const cJSON *item = cJSON_GetObjectItemCaseSensitive(root, "text");
            if (cJSON_IsString(item) && item->valuestring != NULL) {
                strncpy(text, item->valuestring, sizeof(text) - 1);
            }
            cJSON_Delete(root);
        }
    }

    bsp_display_lock(0);
    if (text[0] != '\0') {
        set_draft_ui(text);
    } else {
        set_draft_ui("没听清，请再试");
    }
    bsp_display_unlock();

    if (text[0] != '\0') {
        speak_text(text);
    }
    s_busy = false;
    vTaskDelete(NULL);
}

static void json_escape(const char *src, char *dst, size_t cap)
{
    size_t o = 0;
    for (size_t i = 0; src[i] != '\0' && o + 2 < cap; i++) {
        char c = src[i];
        if (c == '"' || c == '\\') {
            if (o + 3 >= cap) {
                break;
            }
            dst[o++] = '\\';
            dst[o++] = c;
        } else if ((unsigned char)c < 0x20) {
            dst[o++] = ' ';
        } else {
            dst[o++] = c;
        }
    }
    dst[o] = '\0';
}

static void send_task(void *arg)
{
    (void)arg;
    char escaped[512];
    char sid[40];
    char body[640];
    const session_t *cur = session_store_current();
    json_escape(s_draft, escaped, sizeof(escaped));
    json_escape(cur ? cur->id : "", sid, sizeof(sid));
    snprintf(body, sizeof(body), "{\"text\":\"%s\",\"session_id\":\"%s\"}", escaped, sid);
    char resp[128] = {0};
    http_post("/tab5/send", "application/json", body, (int)strlen(body), resp, sizeof(resp));

    bsp_display_lock(0);
    if (cur != NULL && s_draft[0] != '\0') {
        message_t msg;
        memset(&msg, 0, sizeof(msg));
        snprintf(msg.id, sizeof(msg.id), "local-%u", (unsigned)xTaskGetTickCount());
        strncpy(msg.session_id, cur->id, sizeof(msg.session_id) - 1);
        msg.role = MSG_USER;
        strncpy(msg.text, s_draft, sizeof(msg.text) - 1);
        session_store_add_message(&msg);
    }
    set_draft_ui("");
    conversation_view_refresh_current();
    bsp_display_unlock();
    s_busy = false;
    vTaskDelete(NULL);
}

void voice_input_init(void)
{
    s_draft[0] = '\0';
    audio_cue_init();
}

void voice_input_bind(lv_obj_t *draft_label)
{
    s_draft_label = draft_label;
    if (s_draft_label != NULL) {
        lv_label_set_text(s_draft_label, "点说话开始");
    }
}

void voice_input_start(void)
{
    if (s_busy) {
        return;
    }
    s_busy = true;
    s_listening = true;
    audio_record_prepare();
    show_listen_overlay();
    set_draft_ui("正在听…");
    xTaskCreate(voice_task, "tab5_voice", 12288, NULL, 4, NULL);
}

void voice_input_finish(void)
{
    if (!s_listening) {
        return;
    }
    audio_record_stop();
}

void voice_input_send(void)
{
    if (s_busy || s_draft[0] == '\0') {
        return;
    }
    s_busy = true;
    xTaskCreate(send_task, "tab5_send", 8192, NULL, 4, NULL);
}

void voice_input_type(const char *text)
{
    if (s_busy || text == NULL || text[0] == '\0') {
        return;
    }
    if (strcmp(s_draft, "点说话开始") == 0 || strcmp(s_draft, "没听清，请再试") == 0 ||
        strcmp(s_draft, "正在听…") == 0) {
        s_draft[0] = '\0';
    }
    size_t used = strlen(s_draft);
    size_t add = strlen(text);
    if (used + add >= sizeof(s_draft)) {
        return;
    }
    memcpy(s_draft + used, text, add + 1);
    bsp_display_lock(0);
    set_draft_ui(s_draft);
    bsp_display_unlock();
}

void voice_input_backspace(void)
{
    if (s_busy || s_draft[0] == '\0') {
        return;
    }
    size_t n = strlen(s_draft);
    n--;
    while (n > 0 && ((unsigned char)s_draft[n] & 0xC0) == 0x80) {
        n--;
    }
    s_draft[n] = '\0';
    bsp_display_lock(0);
    set_draft_ui(s_draft);
    bsp_display_unlock();
}

const char *voice_input_draft(void)
{
    return s_draft;
}
