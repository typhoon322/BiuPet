#include "conversation_view.h"

#include <string.h>
#include "markdown.h"
#include "session_store.h"
#include "theme.h"
#include "voice_input.h"

static lv_obj_t *s_root = NULL;
static lv_obj_t *s_header = NULL;
static lv_obj_t *s_messages = NULL;
static lv_obj_t *s_draft = NULL;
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

static void apply_cjk_font(lv_obj_t *obj, uint32_t color)
{
    lv_obj_set_style_text_font(obj, &font_cjk_18, 0);
    lv_obj_set_style_text_color(obj, lv_color_hex(color), 0);
}

static void on_speak(lv_event_t *e)
{
    (void)e;
    voice_input_start();
}

static void on_send(lv_event_t *e)
{
    (void)e;
    voice_input_send();
}

static lv_obj_t *make_button(lv_obj_t *parent, const char *label, lv_event_cb_t cb)
{
    lv_obj_t *btn = lv_button_create(parent);
    lv_obj_set_size(btn, 88, 36);
    lv_obj_set_style_radius(btn, 8, 0);
    lv_obj_set_style_bg_color(btn, lv_color_hex(UI_COLOR_ACCENT), 0);
    lv_obj_add_event_cb(btn, cb, LV_EVENT_CLICKED, NULL);
    lv_obj_t *text = lv_label_create(btn);
    lv_label_set_text(text, label);
    apply_cjk_font(text, 0x102018);
    lv_obj_center(text);
    return btn;
}

static void markdown_plain_text(const char *src, char *out, size_t cap)
{
    md_span_t spans[24];
    int n = markdown_parse(src, spans, 24);
    size_t used = 0;
    if (out == NULL || cap == 0) {
        return;
    }
    out[0] = '\0';
    if (n <= 0) {
        strncpy(out, src && src[0] ? src : "", cap - 1);
        out[cap - 1] = '\0';
        return;
    }
    for (int i = 0; i < n && used + 1 < cap; i++) {
        size_t len = strlen(spans[i].text);
        if (used + len >= cap) {
            len = cap - 1 - used;
        }
        memcpy(out + used, spans[i].text, len);
        used += len;
        out[used] = '\0';
    }
}

static bool message_is_short(const char *src, int32_t text_w)
{
    char plain[MESSAGE_TEXT_MAX];
    lv_point_t size;
    markdown_plain_text(src, plain, sizeof(plain));
    if (strchr(plain, '\n') != NULL) {
        return false;
    }
    lv_text_get_size(&size, plain, &font_cjk_18, 0, 0, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
    return size.x > 0 && size.x <= text_w;
}

static void fill_markdown(lv_obj_t *group, const char *src)
{
    md_span_t spans[24];
    int n = markdown_parse(src, spans, 24);
    if (n <= 0) {
        lv_span_t *span = lv_spangroup_add_span(group);
        lv_span_set_text(span, src && src[0] ? src : "(空消息)");
        lv_style_set_text_font(lv_span_get_style(span), &font_cjk_18);
        lv_style_set_text_color(lv_span_get_style(span), lv_color_hex(UI_COLOR_TEXT));
        return;
    }
    for (int i = 0; i < n; i++) {
        lv_span_t *span = lv_spangroup_add_span(group);
        lv_span_set_text(span, spans[i].text);
        lv_style_t *style = lv_span_get_style(span);
        lv_style_set_text_font(style, &font_cjk_18);
        if (spans[i].style == MD_BOLD || spans[i].style == MD_HEADING) {
            lv_style_set_text_color(style, lv_color_hex(UI_COLOR_ACCENT));
        } else if (spans[i].style == MD_CODE) {
            lv_style_set_text_color(style, lv_color_hex(UI_COLOR_WORKING));
        } else {
            lv_style_set_text_color(style, lv_color_hex(UI_COLOR_TEXT));
        }
    }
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
    lv_obj_set_size(input, LV_PCT(100), 52);
    lv_obj_set_style_bg_color(input, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_radius(input, 10, 0);
    lv_obj_set_style_border_width(input, 0, 0);
    lv_obj_set_style_pad_all(input, 8, 0);
    lv_obj_set_style_pad_column(input, 8, 0);
    lv_obj_clear_flag(input, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_flex_flow(input, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(input, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

    s_draft = lv_label_create(input);
    lv_obj_set_flex_grow(s_draft, 1);
    lv_label_set_long_mode(s_draft, LV_LABEL_LONG_DOT);
    apply_cjk_font(s_draft, UI_COLOR_MUTED);
    make_button(input, "说话", on_speak);
    make_button(input, "发送", on_send);
    voice_input_bind(s_draft);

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

        bool short_msg = message_is_short(s_msgs[i].text, text_w);
        lv_obj_t *bubble = lv_obj_create(row);
        if (short_msg) {
            lv_obj_set_width(bubble, LV_SIZE_CONTENT);
        } else {
            lv_obj_set_width(bubble, bubble_w);
        }
        lv_obj_set_height(bubble, LV_SIZE_CONTENT);
        lv_obj_set_style_max_width(bubble, bubble_w, 0);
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

        lv_obj_t *group = lv_spangroup_create(bubble);
        if (short_msg) {
            lv_obj_set_width(group, LV_SIZE_CONTENT);
        } else {
            lv_obj_set_width(group, text_w);
        }
        lv_obj_set_style_max_width(group, text_w, 0);
        lv_spangroup_set_mode(group, short_msg ? LV_SPAN_MODE_EXPAND : LV_SPAN_MODE_BREAK);
        lv_obj_set_style_text_font(group, &font_cjk_18, 0);
        fill_markdown(group, s_msgs[i].text);
        lv_spangroup_refresh(group);
    }

    lv_obj_update_layout(s_messages);
    uint32_t count = lv_obj_get_child_count(s_messages);
    if (count > 0) {
        lv_obj_scroll_to_view(lv_obj_get_child(s_messages, count - 1), LV_ANIM_OFF);
    }
}

void conversation_view_refresh_current(void)
{
    conversation_view_refresh(s_root);
}
