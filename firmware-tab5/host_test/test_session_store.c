#include <stdio.h>
#include <string.h>
#include "../main/mock_session_source.h"
#include "../main/live_session_source.h"
#include "../main/live_session_apply.h"
#include "../main/session_store.h"

static int g_fails = 0;

#define CHECK(cond) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        g_fails++; \
    } \
} while (0)

static session_t make_session(const char *id, const char *title, session_status_t status)
{
    session_t s;
    memset(&s, 0, sizeof(s));
    strncpy(s.id, id, SESSION_ID_MAX - 1);
    strncpy(s.title, title, SESSION_TITLE_MAX - 1);
    s.status = status;
    s.updated_at = 100;
    strncpy(s.preview, "preview", SESSION_PREVIEW_MAX - 1);
    return s;
}

static message_t make_message(const char *id, const char *session_id, message_role_t role, const char *text)
{
    message_t m;
    memset(&m, 0, sizeof(m));
    strncpy(m.id, id, SESSION_ID_MAX - 1);
    strncpy(m.session_id, session_id, SESSION_ID_MAX - 1);
    m.role = role;
    strncpy(m.text, text, MESSAGE_TEXT_MAX - 1);
    m.created_at = 101;
    return m;
}

static void test_empty_store(void)
{
    session_store_reset();
    session_t out[SESSION_MAX];
    CHECK(session_store_list(out, SESSION_MAX) == 0);
    CHECK(session_store_current() == NULL);
    CHECK(session_store_select("missing") == false);
}

static void test_select_and_messages(void)
{
    session_store_reset();
    session_t a = make_session("s1", "Alpha", SESSION_WORKING);
    session_t b = make_session("s2", "Beta", SESSION_IDLE);
    CHECK(session_store_add_session(&a) == true);
    CHECK(session_store_add_session(&b) == true);

    message_t m1 = make_message("m1", "s1", MSG_USER, "hello");
    message_t m2 = make_message("m2", "s2", MSG_AGENT, "world");
    CHECK(session_store_add_message(&m1) == true);
    CHECK(session_store_add_message(&m2) == true);

    CHECK(session_store_select("s1") == true);
    CHECK(session_store_current() != NULL);
    CHECK(strcmp(session_store_current()->id, "s1") == 0);

    message_t msgs[MESSAGE_MAX];
    CHECK(session_store_messages("s1", msgs, MESSAGE_MAX) == 1);
    CHECK(strcmp(msgs[0].text, "hello") == 0);

    CHECK(session_store_select("nope") == false);
    CHECK(strcmp(session_store_current()->id, "s1") == 0);
}

static void test_missing_fields(void)
{
    session_store_reset();
    session_t s = make_session("s1", "", SESSION_COMPLETED);
    s.preview[0] = '\0';
    CHECK(session_store_add_session(&s) == true);
    CHECK(session_store_select("s1") == true);
    CHECK(strcmp(session_store_current()->title, "(无标题)") == 0);

    message_t bad;
    memset(&bad, 0, sizeof(bad));
    strncpy(bad.id, "m1", SESSION_ID_MAX - 1);
    strncpy(bad.session_id, "s1", SESSION_ID_MAX - 1);
    bad.role = MSG_TOOL;
    CHECK(session_store_add_message(&bad) == true);

    message_t msgs[MESSAGE_MAX];
    CHECK(session_store_messages("s1", msgs, MESSAGE_MAX) == 1);
    CHECK(strcmp(msgs[0].text, "(空消息)") == 0);

    message_t no_id;
    memset(&no_id, 0, sizeof(no_id));
    strncpy(no_id.session_id, "s1", SESSION_ID_MAX - 1);
    CHECK(session_store_add_message(&no_id) == false);
}

static void test_mock_source_loads_sessions(void)
{
    session_store_reset();
    CHECK(mock_session_source_load() == true);
    session_t out[SESSION_MAX];
    int n = session_store_list(out, SESSION_MAX);
    CHECK(n == 5);
    CHECK(session_store_current() != NULL);
    CHECK(strcmp(session_store_current()->id, "tab5-ui") == 0);

    bool found_empty_preview = false;
    message_t msgs[MESSAGE_MAX];
    for (int i = 0; i < n; i++) {
        if (strcmp(out[i].id, "empty-preview") == 0) {
            found_empty_preview = true;
            CHECK(out[i].preview[0] == '\0');
        }
        CHECK(session_store_messages(out[i].id, msgs, MESSAGE_MAX) >= 1);
    }
    CHECK(found_empty_preview);
}

static void test_live_source_returns_empty(void)
{
    session_t sessions[SESSION_MAX];
    message_t messages[MESSAGE_MAX];
    CHECK(live_session_source_list(sessions, SESSION_MAX) == 0);
    CHECK(live_session_source_messages("s1", messages, MESSAGE_MAX) == 0);
}

static void test_live_apply_replaces_store_with_real_snapshot(void)
{
    session_store_reset();
    CHECK(mock_session_source_load() == true);

    const char *json =
        "{"
        "\"v\":1,"
        "\"status\":\"已连接\","
        "\"sessions\":["
        "{"
        "\"id\":\"abcd1234\","
        "\"title\":\"CodexPet\","
        "\"status\":\"working\","
        "\"updated_at\":1700000000,"
        "\"preview\":\"开始做真实数据\","
        "\"messages\":["
        "{\"id\":\"m1\",\"role\":\"user\",\"text\":\"显示出来了，开始做真实数据吧\",\"created_at\":1},"
        "{\"id\":\"m2\",\"role\":\"agent\",\"text\":\"先接上本机真实会话。\",\"created_at\":2},"
        "{\"id\":\"m3\",\"role\":\"tool\",\"text\":\"Read\",\"created_at\":3}"
        "]"
        "}"
        "]"
        "}";

    CHECK(live_session_apply_json(json) == true);
    CHECK(strcmp(live_session_link_status(), "已连接") == 0);

    session_t out[SESSION_MAX];
    CHECK(session_store_list(out, SESSION_MAX) == 1);
    CHECK(strcmp(out[0].id, "abcd1234") == 0);
    CHECK(strcmp(out[0].title, "CodexPet") == 0);
    CHECK(out[0].status == SESSION_WORKING);
    CHECK(session_store_current() != NULL);
    CHECK(strcmp(session_store_current()->id, "abcd1234") == 0);

    message_t msgs[MESSAGE_MAX];
    CHECK(session_store_messages("abcd1234", msgs, MESSAGE_MAX) == 3);
    CHECK(strcmp(msgs[0].text, "显示出来了，开始做真实数据吧") == 0);
    CHECK(msgs[2].role == MSG_TOOL);
}

static void test_live_apply_detects_unchanged_snapshot(void)
{
    const char *json =
        "{"
        "\"status\":\"已连接\","
        "\"sessions\":[]"
        "}";
    CHECK(live_session_apply_json(json) == true);
    CHECK(live_session_json_unchanged(json) == true);
    CHECK(live_session_json_unchanged("{\"status\":\"工作中\",\"sessions\":[]}") == false);

    const char *with_time =
        "{"
        "\"status\":\"已连接\","
        "\"sessions\":[{"
        "\"id\":\"s1\",\"title\":\"Tab5\",\"status\":\"working\","
        "\"updated_at\":10,\"preview\":\"hello\","
        "\"messages\":[{\"id\":\"m1\",\"role\":\"user\",\"text\":\"hello\",\"created_at\":10}]"
        "}]"
        "}";
    const char *later_time =
        "{"
        "\"status\":\"已连接\","
        "\"sessions\":[{"
        "\"id\":\"s1\",\"title\":\"Tab5\",\"status\":\"working\","
        "\"updated_at\":13,\"preview\":\"hello\","
        "\"messages\":[{\"id\":\"m1\",\"role\":\"user\",\"text\":\"hello\",\"created_at\":13}]"
        "}]"
        "}";
    CHECK(live_session_apply_json(with_time) == true);
    CHECK(live_session_json_unchanged(later_time) == true);
}

static void test_live_apply_rejects_bad_json_and_keeps_store(void)
{
    session_store_reset();
    CHECK(mock_session_source_load() == true);
    CHECK(live_session_apply_json("{not json") == false);
    session_t out[SESSION_MAX];
    CHECK(session_store_list(out, SESSION_MAX) == 5);
}

int main(void)
{
    test_empty_store();
    test_select_and_messages();
    test_missing_fields();
    test_mock_source_loads_sessions();
    test_live_source_returns_empty();
    test_live_apply_replaces_store_with_real_snapshot();
    test_live_apply_detects_unchanged_snapshot();
    test_live_apply_rejects_bad_json_and_keeps_store();
    if (g_fails) {
        fprintf(stderr, "%d checks failed\n", g_fails);
        return 1;
    }
    printf("all session_store tests passed\n");
    return 0;
}