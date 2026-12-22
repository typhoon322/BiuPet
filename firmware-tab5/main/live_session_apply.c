#include "live_session_apply.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "session_store.h"

static char s_link_status[32] = "等待 Mac";
static char *s_last_json = NULL;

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

static session_status_t parse_status(const char *status)
{
    if (status != NULL && strcmp(status, "working") == 0) {
        return SESSION_WORKING;
    }
    if (status != NULL && strcmp(status, "completed") == 0) {
        return SESSION_COMPLETED;
    }
    return SESSION_IDLE;
}

static message_role_t parse_role(const char *role)
{
    if (role != NULL && strcmp(role, "user") == 0) {
        return MSG_USER;
    }
    if (role != NULL && strcmp(role, "tool") == 0) {
        return MSG_TOOL;
    }
    return MSG_AGENT;
}

const char *live_session_link_status(void)
{
    return s_link_status;
}

void live_session_set_link_status(const char *status)
{
    copy_trunc(s_link_status, sizeof(s_link_status), status ? status : "等待 Mac");
}

static const char *json_string(const cJSON *obj, const char *key)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(obj, key);
    if (cJSON_IsString(item) && item->valuestring != NULL) {
        return item->valuestring;
    }
    return "";
}

static bool messages_look_same(const cJSON *left, const cJSON *right)
{
    int n = cJSON_IsArray(left) ? cJSON_GetArraySize(left) : 0;
    int m = cJSON_IsArray(right) ? cJSON_GetArraySize(right) : 0;
    if (n != m) {
        return false;
    }
    for (int i = 0; i < n; i++) {
        const cJSON *a = cJSON_GetArrayItem(left, i);
        const cJSON *b = cJSON_GetArrayItem(right, i);
        if (!cJSON_IsObject(a) || !cJSON_IsObject(b)) {
            return false;
        }
        if (strcmp(json_string(a, "id"), json_string(b, "id")) != 0 ||
            strcmp(json_string(a, "role"), json_string(b, "role")) != 0 ||
            strcmp(json_string(a, "text"), json_string(b, "text")) != 0) {
            return false;
        }
    }
    return true;
}

static bool sessions_look_same(const cJSON *left, const cJSON *right)
{
    int n = cJSON_IsArray(left) ? cJSON_GetArraySize(left) : 0;
    int m = cJSON_IsArray(right) ? cJSON_GetArraySize(right) : 0;
    if (n != m) {
        return false;
    }
    for (int i = 0; i < n; i++) {
        const cJSON *a = cJSON_GetArrayItem(left, i);
        const cJSON *b = cJSON_GetArrayItem(right, i);
        if (!cJSON_IsObject(a) || !cJSON_IsObject(b)) {
            return false;
        }
        if (strcmp(json_string(a, "id"), json_string(b, "id")) != 0 ||
            strcmp(json_string(a, "title"), json_string(b, "title")) != 0 ||
            strcmp(json_string(a, "status"), json_string(b, "status")) != 0 ||
            strcmp(json_string(a, "preview"), json_string(b, "preview")) != 0 ||
            !messages_look_same(cJSON_GetObjectItemCaseSensitive(a, "messages"),
                                cJSON_GetObjectItemCaseSensitive(b, "messages"))) {
            return false;
        }
    }
    return true;
}

bool live_session_json_unchanged(const char *json)
{
    if (json == NULL || s_last_json == NULL) {
        return false;
    }
    if (strcmp(s_last_json, json) == 0) {
        return true;
    }
    cJSON *prev = cJSON_Parse(s_last_json);
    cJSON *next = cJSON_Parse(json);
    bool same = false;
    if (prev != NULL && next != NULL) {
        same = strcmp(json_string(prev, "status"), json_string(next, "status")) == 0 &&
               sessions_look_same(cJSON_GetObjectItemCaseSensitive(prev, "sessions"),
                                  cJSON_GetObjectItemCaseSensitive(next, "sessions"));
    }
    cJSON_Delete(prev);
    cJSON_Delete(next);
    return same;
}

static void remember_json(const char *json)
{
    size_t len = strlen(json);
    char *copy = realloc(s_last_json, len + 1);
    if (copy == NULL) {
        return;
    }
    memcpy(copy, json, len + 1);
    s_last_json = copy;
}

bool live_session_apply_json(const char *json)
{
    if (json == NULL || json[0] == '\0') {
        return false;
    }
    cJSON *root = cJSON_Parse(json);
    if (root == NULL) {
        return false;
    }

    char keep_id[SESSION_ID_MAX] = {0};
    const session_t *current = session_store_current();
    if (current != NULL) {
        copy_trunc(keep_id, sizeof(keep_id), current->id);
    }

    const cJSON *status = cJSON_GetObjectItemCaseSensitive(root, "status");
    if (cJSON_IsString(status) && status->valuestring != NULL) {
        copy_trunc(s_link_status, sizeof(s_link_status), status->valuestring);
    } else {
        copy_trunc(s_link_status, sizeof(s_link_status), "已连接");
    }

    session_store_reset();

    const cJSON *sessions = cJSON_GetObjectItemCaseSensitive(root, "sessions");
    if (!cJSON_IsArray(sessions)) {
        cJSON_Delete(root);
        return false;
    }

    const cJSON *item = NULL;
    cJSON_ArrayForEach(item, sessions)
    {
        if (!cJSON_IsObject(item)) {
            continue;
        }
        const cJSON *id = cJSON_GetObjectItemCaseSensitive(item, "id");
        if (!cJSON_IsString(id) || id->valuestring == NULL || id->valuestring[0] == '\0') {
            continue;
        }
        session_t session;
        memset(&session, 0, sizeof(session));
        copy_trunc(session.id, sizeof(session.id), id->valuestring);
        const cJSON *title = cJSON_GetObjectItemCaseSensitive(item, "title");
        copy_trunc(session.title, sizeof(session.title),
                   cJSON_IsString(title) ? title->valuestring : "");
        const cJSON *st = cJSON_GetObjectItemCaseSensitive(item, "status");
        session.status = parse_status(cJSON_IsString(st) ? st->valuestring : NULL);
        const cJSON *updated = cJSON_GetObjectItemCaseSensitive(item, "updated_at");
        session.updated_at = cJSON_IsNumber(updated) ? (uint32_t)updated->valuedouble : 0;
        const cJSON *preview = cJSON_GetObjectItemCaseSensitive(item, "preview");
        copy_trunc(session.preview, sizeof(session.preview),
                   cJSON_IsString(preview) ? preview->valuestring : "");
        if (!session_store_add_session(&session)) {
            continue;
        }

        const cJSON *messages = cJSON_GetObjectItemCaseSensitive(item, "messages");
        if (!cJSON_IsArray(messages)) {
            continue;
        }
        const cJSON *msg = NULL;
        cJSON_ArrayForEach(msg, messages)
        {
            if (!cJSON_IsObject(msg)) {
                continue;
            }
            message_t out;
            memset(&out, 0, sizeof(out));
            const cJSON *mid = cJSON_GetObjectItemCaseSensitive(msg, "id");
            if (cJSON_IsString(mid) && mid->valuestring != NULL) {
                copy_trunc(out.id, sizeof(out.id), mid->valuestring);
            } else {
                copy_trunc(out.id, sizeof(out.id), session.id);
            }
            copy_trunc(out.session_id, sizeof(out.session_id), session.id);
            const cJSON *role = cJSON_GetObjectItemCaseSensitive(msg, "role");
            out.role = parse_role(cJSON_IsString(role) ? role->valuestring : NULL);
            const cJSON *text = cJSON_GetObjectItemCaseSensitive(msg, "text");
            copy_trunc(out.text, sizeof(out.text), cJSON_IsString(text) ? text->valuestring : "");
            const cJSON *created = cJSON_GetObjectItemCaseSensitive(msg, "created_at");
            out.created_at = cJSON_IsNumber(created) ? (uint32_t)created->valuedouble : 0;
            session_store_add_message(&out);
        }
    }

    if (keep_id[0] != '\0' && session_store_select(keep_id)) {
        remember_json(json);
        cJSON_Delete(root);
        return true;
    }
    session_t listed[SESSION_MAX];
    int n = session_store_list(listed, SESSION_MAX);
    if (n > 0) {
        session_store_select(listed[0].id);
    }
    remember_json(json);
    cJSON_Delete(root);
    return true;
}
