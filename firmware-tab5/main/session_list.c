#include "session_list.h"

#include <string.h>
#include "session_store.h"
#include "theme.h"

static session_list_select_cb_t s_on_select = NULL;
static char s_row_ids[SESSION_MAX][SESSION_ID_MAX];

static uint32_t status_color(session_status_t status)
{
    if (status == SESSION_WORKING) {
        return UI_COLOR_WORKING;
    }
    if (status == SESSION_COMPLETED) {
        return UI_COLOR_DONE;
    }
    return UI_COLOR_IDLE;
}

static void on_row_clicked(lv_event_t *e)
{
    const char *id = (const char *)lv_event_get_user_data(e);
    if (id == NULL || s_on_select == NULL) {
        return;
    }
    s_on_select(id);
}

lv_obj_t *session_list_create(lv_obj_t *parent, session_list_select_cb_t on_select)
{
    s_on_select = on_select;
    lv_obj_t *list = lv_obj_create(parent);
    lv_obj_set_size(list, LV_PCT(100), LV_PCT(100));
    lv_obj_set_style_bg_opa(list, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(list, 0, 0);
    lv_obj_set_style_pad_all(list, 0, 0);
    lv_obj_set_flex_flow(list, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(list, 8, 0);
    lv_obj_set_scroll_dir(list, LV_DIR_VER);
    session_list_refresh(list);
    return list;
}

void session_list_refresh(lv_obj_t *list)
{
    if (list == NULL) {
        return;
    }
    lv_obj_clean(list);

    session_t sessions[SESSION_MAX];
    int n = session_store_list(sessions, SESSION_MAX);
    if (n == 0) {
        lv_obj_t *empty = lv_label_create(list);
        lv_label_set_text(empty, "暂无会话");
        lv_obj_set_style_text_font(empty, &font_cjk_18, 0);
        lv_obj_set_style_text_color(empty, lv_color_hex(UI_COLOR_MUTED), 0);
        return;
    }

    const session_t *current = session_store_current();
    for (int i = 0; i < n; i++) {
        lv_obj_t *row = lv_button_create(list);
        lv_obj_set_width(row, LV_PCT(100));
        lv_obj_set_height(row, sessions[i].preview[0] ? 80 : 60);
        bool selected = current && strcmp(current->id, sessions[i].id) == 0;
        lv_obj_set_style_bg_color(row, lv_color_hex(selected ? UI_COLOR_PANEL_ALT : UI_COLOR_PANEL), 0);
        lv_obj_set_style_bg_color(row, lv_color_hex(UI_COLOR_PANEL_ALT), LV_STATE_PRESSED);
        lv_obj_set_style_radius(row, 10, 0);
        lv_obj_set_style_border_width(row, selected ? 2 : 0, 0);
        lv_obj_set_style_border_color(row, lv_color_hex(UI_COLOR_ACCENT), 0);
        lv_obj_set_style_pad_all(row, 0, 0);
        lv_obj_set_style_pad_hor(row, 0, 0);
        lv_obj_set_style_pad_ver(row, 0, 0);
        lv_obj_set_style_pad_all(row, 0, LV_STATE_PRESSED);
        lv_obj_set_style_pad_hor(row, 0, LV_STATE_PRESSED);
        lv_obj_set_style_pad_ver(row, 0, LV_STATE_PRESSED);

        lv_obj_update_layout(list);
        int32_t content_w = lv_obj_get_content_width(row);
        const int32_t label_x = 28;
        const int32_t right_inset = 8;
        int32_t label_w = content_w - label_x - right_inset;
        if (label_w < 0) {
            label_w = 0;
        }
        int32_t line_h = lv_font_get_line_height(&font_cjk_18);

        lv_obj_t *dot = lv_obj_create(row);
        lv_obj_set_size(dot, 10, 10);
        lv_obj_align(dot, LV_ALIGN_LEFT_MID, 8, 0);
        lv_obj_set_style_radius(dot, LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(dot, lv_color_hex(status_color(sessions[i].status)), 0);
        lv_obj_set_style_border_width(dot, 0, 0);
        lv_obj_clear_flag(dot, LV_OBJ_FLAG_CLICKABLE);

        lv_obj_t *title = lv_label_create(row);
        lv_label_set_text(title, sessions[i].title);
        lv_label_set_long_mode(title, LV_LABEL_LONG_DOT);
        lv_obj_set_width(title, label_w);
        lv_obj_set_height(title, line_h);
        lv_obj_set_style_text_font(title, &font_cjk_18, 0);
        lv_obj_set_style_text_color(title, lv_color_hex(UI_COLOR_TEXT), 0);
        lv_obj_align(title, LV_ALIGN_TOP_LEFT, label_x, 8);

        if (sessions[i].preview[0] != '\0') {
            lv_obj_t *preview = lv_label_create(row);
            lv_label_set_text(preview, sessions[i].preview);
            lv_label_set_long_mode(preview, LV_LABEL_LONG_DOT);
            lv_obj_set_width(preview, label_w);
            lv_obj_set_height(preview, line_h);
            lv_obj_set_style_text_font(preview, &font_cjk_18, 0);
            lv_obj_set_style_text_color(preview, lv_color_hex(UI_COLOR_MUTED), 0);
            lv_obj_align(preview, LV_ALIGN_BOTTOM_LEFT, label_x, -8);
        }

        strncpy(s_row_ids[i], sessions[i].id, SESSION_ID_MAX - 1);
        s_row_ids[i][SESSION_ID_MAX - 1] = '\0';
        lv_obj_add_event_cb(row, on_row_clicked, LV_EVENT_CLICKED, s_row_ids[i]);
    }
}
