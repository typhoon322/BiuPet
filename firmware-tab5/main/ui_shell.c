#include "ui_shell.h"

#include "device_status.h"
#include "theme.h"

static ui_shell_t s_shell;

static lv_obj_t *make_label(lv_obj_t *parent, const char *text, uint32_t color)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_style_text_font(label, &font_cjk_18, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(color), 0);
    return label;
}

static lv_obj_t *make_icon(lv_obj_t *parent, const char *text)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_style_text_font(label, &lv_font_montserrat_18, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(UI_COLOR_MUTED), 0);
    return label;
}

ui_shell_t *ui_shell_create(lv_obj_t *screen)
{
    lv_obj_set_style_bg_color(screen, lv_color_hex(UI_COLOR_BG), 0);
    lv_obj_set_style_pad_all(screen, 0, 0);
    lv_obj_clear_flag(screen, LV_OBJ_FLAG_SCROLLABLE);

    s_shell.root = screen;

    s_shell.top_bar = lv_obj_create(screen);
    lv_obj_set_size(s_shell.top_bar, UI_W, UI_TOP_H);
    lv_obj_set_pos(s_shell.top_bar, 0, 0);
    lv_obj_set_style_bg_color(s_shell.top_bar, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_border_width(s_shell.top_bar, 0, 0);
    lv_obj_set_style_radius(s_shell.top_bar, 0, 0);
    lv_obj_set_style_pad_hor(s_shell.top_bar, 16, 0);
    lv_obj_set_style_pad_ver(s_shell.top_bar, 0, 0);
    lv_obj_clear_flag(s_shell.top_bar, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *title = make_label(s_shell.top_bar, "AgentPet", UI_COLOR_TEXT);
    lv_obj_align(title, LV_ALIGN_LEFT_MID, 0, 0);

    s_shell.time_label = make_label(s_shell.top_bar, "--:--", UI_COLOR_MUTED);
    lv_obj_align(s_shell.time_label, LV_ALIGN_RIGHT_MID, 0, 0);
    s_shell.battery_label = make_icon(s_shell.top_bar, LV_SYMBOL_BATTERY_EMPTY);
    lv_obj_align(s_shell.battery_label, LV_ALIGN_RIGHT_MID, -78, 0);
    s_shell.bt_label = make_icon(s_shell.top_bar, LV_SYMBOL_BLUETOOTH);
    lv_obj_align(s_shell.bt_label, LV_ALIGN_RIGHT_MID, -128, 0);
    s_shell.wifi_label = make_icon(s_shell.top_bar, LV_SYMBOL_WIFI);
    lv_obj_align(s_shell.wifi_label, LV_ALIGN_RIGHT_MID, -178, 0);
    s_shell.status_label = make_label(s_shell.top_bar, "正在连接", UI_COLOR_ACCENT);
    lv_obj_align(s_shell.status_label, LV_ALIGN_RIGHT_MID, -230, 0);

    s_shell.list_pane = lv_obj_create(screen);
    lv_obj_set_size(s_shell.list_pane, UI_LIST_W, UI_H - UI_TOP_H);
    lv_obj_set_pos(s_shell.list_pane, 0, UI_TOP_H);
    lv_obj_set_style_bg_color(s_shell.list_pane, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_border_width(s_shell.list_pane, 0, 0);
    lv_obj_set_style_radius(s_shell.list_pane, 0, 0);
    lv_obj_set_style_pad_all(s_shell.list_pane, 8, 0);
    lv_obj_clear_flag(s_shell.list_pane, LV_OBJ_FLAG_SCROLLABLE);

    s_shell.chat_pane = lv_obj_create(screen);
    lv_obj_set_size(s_shell.chat_pane, UI_W - UI_LIST_W, UI_H - UI_TOP_H);
    lv_obj_set_pos(s_shell.chat_pane, UI_LIST_W, UI_TOP_H);
    lv_obj_set_style_bg_color(s_shell.chat_pane, lv_color_hex(UI_COLOR_BG), 0);
    lv_obj_set_style_border_width(s_shell.chat_pane, 0, 0);
    lv_obj_set_style_radius(s_shell.chat_pane, 0, 0);
    lv_obj_set_style_pad_all(s_shell.chat_pane, 12, 0);
    lv_obj_clear_flag(s_shell.chat_pane, LV_OBJ_FLAG_SCROLLABLE);

    return &s_shell;
}

void ui_shell_set_status(ui_shell_t *shell, const char *status)
{
    if (shell == NULL || shell->status_label == NULL) {
        return;
    }
    lv_label_set_text(shell->status_label, status ? status : "--");
}

void ui_shell_set_device_status(ui_shell_t *shell, const char *wifi, const char *bt,
                                const char *battery, const char *time)
{
    if (shell == NULL) {
        return;
    }
    if (shell->wifi_label != NULL) {
        lv_label_set_text(shell->wifi_label, wifi ? wifi : LV_SYMBOL_WIFI);
        lv_obj_set_style_text_color(
            shell->wifi_label,
            lv_color_hex(device_status_wifi_connected() ? UI_COLOR_ACCENT : UI_COLOR_MUTED),
            0);
    }
    if (shell->bt_label != NULL) {
        lv_label_set_text(shell->bt_label, bt ? bt : LV_SYMBOL_BLUETOOTH);
        lv_obj_set_style_text_color(
            shell->bt_label,
            lv_color_hex(device_status_bt_connected() ? UI_COLOR_ACCENT : UI_COLOR_MUTED),
            0);
    }
    if (shell->battery_label != NULL) {
        lv_label_set_text(shell->battery_label, battery ? battery : LV_SYMBOL_BATTERY_EMPTY);
        int pct = device_status_battery_percent();
        lv_obj_set_style_text_color(
            shell->battery_label,
            lv_color_hex(pct >= 0 ? UI_COLOR_TEXT : UI_COLOR_MUTED),
            0);
    }
    if (shell->time_label != NULL) {
        lv_label_set_text(shell->time_label, time ? time : "--:--");
    }
}
