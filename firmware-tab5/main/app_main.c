#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "lvgl.h"
#include "audio_cue.h"
#include "conversation_view.h"
#include "device_status.h"
#include "live_session_apply.h"
#include "live_session_source.h"
#include "session_list.h"
#include "session_store.h"
#include "theme.h"
#include "ui_shell.h"
#include "tab5_keyboard.h"
#include "voice_input.h"

#include <string.h>

static const char *TAG = "tab5_ui";

static void show_init_error_screen(void)
{
    lv_obj_t *screen = lv_screen_active();
    lv_obj_clean(screen);
    lv_obj_set_style_bg_color(screen, lv_color_hex(UI_COLOR_BG), 0);
    lv_obj_set_style_bg_opa(screen, LV_OPA_COVER, 0);
    lv_obj_t *err = lv_label_create(screen);
    lv_label_set_text(err, "显示初始化失败");
    lv_obj_set_style_text_font(err, &font_cjk_18, 0);
    lv_obj_set_style_text_color(err, lv_color_hex(0xE8EEF4), 0);
    lv_obj_center(err);
}

static void finish_ui_init_error(void)
{
    show_init_error_screen();
    bsp_display_brightness_set(80);
    bsp_display_unlock();
}

static lv_obj_t *s_list = NULL;
static lv_obj_t *s_chat = NULL;
static ui_shell_t *s_shell = NULL;
static session_t s_prev[SESSION_MAX];
static int s_prev_n = 0;

static void remember_sessions(void)
{
    s_prev_n = session_store_list(s_prev, SESSION_MAX);
}

static void play_completion_if_needed(void)
{
    session_t now[SESSION_MAX];
    int n = session_store_list(now, SESSION_MAX);
    for (int i = 0; i < n; i++) {
        session_status_t before = SESSION_IDLE;
        bool seen = false;
        for (int j = 0; j < s_prev_n; j++) {
            if (strcmp(s_prev[j].id, now[i].id) == 0) {
                before = s_prev[j].status;
                seen = true;
                break;
            }
        }
        if (seen && before == SESSION_WORKING && now[i].status != SESSION_WORKING) {
            audio_play_completion();
            audio_announce_completion(now[i].title);
            break;
        }
        if (seen && now[i].status == SESSION_COMPLETED && before != SESSION_COMPLETED) {
            audio_play_completion();
            audio_announce_completion(now[i].title);
            break;
        }
    }
    remember_sessions();
}

static void on_session_selected(const char *session_id)
{
    if (!session_store_select(session_id)) {
        return;
    }
    session_list_refresh(s_list);
    conversation_view_refresh(s_chat);
}

static void refresh_device_status(void)
{
    if (s_shell == NULL) {
        return;
    }
    char wifi[24];
    char bt[16];
    char battery[20];
    char clock[8];
    device_status_format(wifi, sizeof(wifi), bt, sizeof(bt), battery, sizeof(battery), clock, sizeof(clock));
    ui_shell_set_device_status(s_shell, wifi, bt, battery, clock);
}

static void on_live_refresh(lv_timer_t *timer)
{
    (void)timer;
    refresh_device_status();
    if (!live_session_source_take_dirty()) {
        return;
    }
    if (s_shell != NULL) {
        ui_shell_set_status(s_shell, live_session_link_status());
    }
    play_completion_if_needed();
    session_list_refresh(s_list);
    conversation_view_refresh(s_chat);
}

void app_main(void)
{
    session_store_reset();

    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }
    bsp_display_brightness_set(80);

    bsp_display_lock(0);
    bsp_display_rotate(disp, LV_DISPLAY_ROTATION_90);
    ui_shell_t *shell = ui_shell_create(lv_screen_active());
    if (shell == NULL) {
        ESP_LOGE(TAG, "ui_shell_create failed");
        finish_ui_init_error();
        return;
    }
    s_shell = shell;
    device_status_init();
    ui_shell_set_status(shell, live_session_link_status());
    refresh_device_status();
    s_list = session_list_create(shell->list_pane, on_session_selected);
    s_chat = conversation_view_create(shell->chat_pane);
    if (s_list == NULL || s_chat == NULL) {
        ESP_LOGE(TAG, "view create failed");
        finish_ui_init_error();
        return;
    }
    voice_input_init();
    tab5_keyboard_start();
    remember_sessions();
    lv_timer_create(on_live_refresh, 400, NULL);
    bsp_display_unlock();

    live_session_source_start();
    ESP_LOGI(TAG, "Tab5 conversation UI started");
}
