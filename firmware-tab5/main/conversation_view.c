#include "conversation_view.h"

#include "session_store.h"
#include "theme.h"

static lv_obj_t *s_root = NULL;
static lv_obj_t *s_header = NULL;
static lv_obj_t *s_messages = NULL;
static message_t s_msgs[MESSAGE_MAX];

static const char *status_text(session_status_t status)
{
    if (status == SESSION_WORKING) {
        return "工作中";
    }
    if (status == SESSION_COMPLETED) {
        return "完成";
    }
    return "空闲";
}

static void set_opa(void *obj, int32_t v)
{
    lv_obj_set_style_opa((lv_obj_t *)obj, (lv_opa_t)v, 0);
}

static void fade_in(lv_obj_t *obj)
{
    lv_anim_delete(obj, set_opa);
    lv_obj_set_style_opa(obj, LV_OPA_40, 0);
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, obj);
    lv_anim_set_values(&a, LV_OPA_40, LV_OPA_COVER);
    lv_anim_set_time(&a, 120);
    lv_anim_set_exec_cb(&a, set_opa);
    lv_anim_start(&a);
}

static void apply_cjk_font(lv_obj_t *obj, uint32_t color)
{
    lv_obj_set_style_text_font(obj, &font_cjk_18, 0);
    lv_obj_set_style_text_color(obj, lv_color_hex(color), 0);
}

lv_obj_t *conversation_view_create(lv_obj_t *parent)
{
    if (parent == NULL) {
        return NULL;
    }

    lv_obj_t *root = lv_obj_create(parent);
    lv_obj_set_size(root, LV_PCT(100), LV_PCT(100));
    lv_obj_set_style_bg_opa(root, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(root, 0, 0);
    lv_obj_set_style_pad_all(root, 0, 0);
    lv_obj_set_flex_flow(root, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(root, 8, 0);
    lv_obj_clear_flag(root, LV_OBJ_FLAG_SCROLLABLE);

    s_root = root;
    s_header = lv_label_create(root);
    lv_obj_set_width(s_header, LV_PCT(100));
    lv_label_set_long_mode(s_header, LV_LABEL_LONG_DOT);
    apply_cjk_font(s_header, UI_COLOR_TEXT);

    s_messages = lv_obj_create(root);
    lv_obj_set_width(s_messages, LV_PCT(100));
    lv_obj_set_flex_grow(s_messages, 1);
    lv_obj_set_style_bg_opa(s_messages, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(s_messages, 0, 0);
    lv_obj_set_style_pad_all(s_messages, 0, 0);
    lv_obj_set_flex_flow(s_messages, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(s_messages, 8, 0);
    lv_obj_set_scroll_dir(s_messages, LV_DIR_VER);

    lv_obj_t *input = lv_obj_create(root);
    lv_obj_set_size(input, LV_PCT(100), 48);
    lv_obj_set_style_bg_color(input, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_radius(input, 10, 0);
    lv_obj_set_style_border_width(input, 0, 0);
    lv_obj_set_style_pad_all(input, 0, 0);
    lv_obj_clear_flag(input, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_clear_flag(input, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t *hint = lv_label_create(input);
    lv_label_set_text(hint, "输入暂未开放");
    apply_cjk_font(hint, UI_COLOR_MUTED);
    lv_obj_align(hint, LV_ALIGN_LEFT_MID, 12, 0);

    conversation_view_refresh(root);
    return root;
}

void conversation_view_refresh(lv_obj_t *view)
{
    if (view == NULL || s_header == NULL || s_messages == NULL) {
        return;
    }
    if (s_root != NULL && view != s_root) {
        return;
    }

    lv_obj_clean(s_messages);
    const session_t *current = session_store_current();
    if (current == NULL) {
        lv_label_set_text(s_header, "暂无会话");
        fade_in(s_messages);
        return;
    }

    lv_label_set_text_fmt(s_header, "%s  ·  %s", current->title, status_text(current->status));

    int n = session_store_messages(current->id, s_msgs, MESSAGE_MAX);
    lv_obj_update_layout(s_messages);
    int32_t list_w = lv_obj_get_content_width(s_messages);
    if (list_w <= 0) {
        list_w = UI_W - UI_LIST_W - 24;
    }
    int32_t bubble_w = (list_w * 70) / 100;
    if (bubble_w < 80) {
        bubble_w = list_w > 80 ? 80 : list_w;
    }
    int32_t text_w = bubble_w - 20;
    if (text_w < 1) {
        text_w = 1;
    }

    for (int i = 0; i < n; i++) {
        lv_obj_t *row = lv_obj_create(s_messages);
        lv_obj_set_width(row, LV_PCT(100));
        lv_obj_set_height(row, LV_SIZE_CONTENT);
        lv_obj_set_style_bg_opa(row, LV_OPA_TRANSP, 0);
        lv_obj_set_style_border_width(row, 0, 0);
        lv_obj_set_style_pad_all(row, 0, 0);
        lv_obj_set_style_pad_row(row, 0, 0);
        lv_obj_set_style_pad_column(row, 0, 0);
        lv_obj_clear_flag(row, LV_OBJ_FLAG_SCROLLABLE);
        lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
        if (s_msgs[i].role == MSG_USER) {
            lv_obj_set_flex_align(row, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
        } else {
            lv_obj_set_flex_align(row, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
        }

        lv_obj_t *bubble = lv_obj_create(row);
        lv_obj_set_width(bubble, bubble_w);
        lv_obj_set_height(bubble, LV_SIZE_CONTENT);
        lv_obj_set_style_radius(bubble, 12, 0);
        lv_obj_set_style_border_width(bubble, 0, 0);
        lv_obj_set_style_pad_all(bubble, 10, 0);
        lv_obj_clear_flag(bubble, LV_OBJ_FLAG_SCROLLABLE);
        lv_obj_clear_flag(bubble, LV_OBJ_FLAG_CLICKABLE);

        uint32_t bg = UI_COLOR_AGENT;
        if (s_msgs[i].role == MSG_USER) {
            bg = UI_COLOR_USER;
        } else if (s_msgs[i].role == MSG_TOOL) {
            bg = UI_COLOR_TOOL;
        }
        lv_obj_set_style_bg_color(bubble, lv_color_hex(bg), 0);

        lv_obj_t *text = lv_label_create(bubble);
        lv_label_set_text(text, s_msgs[i].text);
        lv_label_set_long_mode(text, LV_LABEL_LONG_WRAP);
        lv_obj_set_width(text, text_w);
        apply_cjk_font(text, UI_COLOR_TEXT);
    }

    lv_obj_update_layout(s_messages);
    uint32_t count = lv_obj_get_child_count(s_messages);
    if (count > 0) {
        lv_obj_scroll_to_view(lv_obj_get_child(s_messages, count - 1), LV_ANIM_OFF);
    }
    fade_in(s_messages);
}
