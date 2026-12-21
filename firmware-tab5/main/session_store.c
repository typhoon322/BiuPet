#include "session_store.h"

#include <string.h>

static session_t s_sessions[SESSION_MAX];
static int s_session_count = 0;
static message_t s_messages[MESSAGE_MAX];
static int s_message_count = 0;
static int s_current = -1;

static void copy_trunc(char *dst, size_t dst_size, const char *src)
{
    if (dst_size == 0) {
        return;
    }
    if (src == NULL) {
        dst[0] = '\0';
        return;
    }
    strncpy(dst, src, dst_size - 1);
    dst[dst_size - 1] = '\0';
}

static int find_session(const char *id)
{
    if (id == NULL || id[0] == '\0') {
        return -1;
    }
    for (int i = 0; i < s_session_count; i++) {
        if (strcmp(s_sessions[i].id, id) == 0) {
            return i;
        }
    }
    return -1;
}

void session_store_reset(void)
{
    memset(s_sessions, 0, sizeof(s_sessions));
    memset(s_messages, 0, sizeof(s_messages));
    s_session_count = 0;
    s_message_count = 0;
    s_current = -1;
}

bool session_store_add_session(const session_t *session)
{
    if (session == NULL || session->id[0] == '\0' || s_session_count >= SESSION_MAX) {
        return false;
    }
    if (find_session(session->id) >= 0) {
        return false;
    }
    session_t copy = *session;
    copy.id[SESSION_ID_MAX - 1] = '\0';
    copy.title[SESSION_TITLE_MAX - 1] = '\0';
    copy.preview[SESSION_PREVIEW_MAX - 1] = '\0';
    if (copy.title[0] == '\0') {
        copy_trunc(copy.title, sizeof(copy.title), "(无标题)");
    }
    s_sessions[s_session_count++] = copy;
    return true;
}

bool session_store_add_message(const message_t *message)
{
    if (message == NULL || message->id[0] == '\0' || message->session_id[0] == '\0') {
        return false;
    }
    if (s_message_count >= MESSAGE_MAX || find_session(message->session_id) < 0) {
        return false;
    }
    message_t copy = *message;
    copy.id[SESSION_ID_MAX - 1] = '\0';
    copy.session_id[SESSION_ID_MAX - 1] = '\0';
    copy.text[MESSAGE_TEXT_MAX - 1] = '\0';
    if (copy.role != MSG_USER && copy.role != MSG_AGENT && copy.role != MSG_TOOL) {
        copy.role = MSG_AGENT;
    }
    if (copy.text[0] == '\0') {
        copy_trunc(copy.text, sizeof(copy.text), "(空消息)");
    }
    s_messages[s_message_count++] = copy;
    return true;
}

int session_store_list(session_t *out, int max)
{
    if (out == NULL || max <= 0) {
        return 0;
    }
    int n = s_session_count < max ? s_session_count : max;
    for (int i = 0; i < n; i++) {
        out[i] = s_sessions[i];
    }
    return n;
}

bool session_store_select(const char *id)
{
    int idx = find_session(id);
    if (idx < 0) {
        return false;
    }
    s_current = idx;
    return true;
}

const session_t *session_store_current(void)
{
    if (s_current < 0 || s_current >= s_session_count) {
        return NULL;
    }
    return &s_sessions[s_current];
}

int session_store_messages(const char *session_id, message_t *out, int max)
{
    if (session_id == NULL || out == NULL || max <= 0) {
        return 0;
    }
    int n = 0;
    for (int i = 0; i < s_message_count && n < max; i++) {
        if (strcmp(s_messages[i].session_id, session_id) == 0) {
            out[n++] = s_messages[i];
        }
    }
    return n;
}