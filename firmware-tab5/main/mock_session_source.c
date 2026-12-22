#include "mock_session_source.h"

#include <string.h>
#include "session_store.h"

static bool add_session(const char *id, const char *title, session_status_t status, const char *preview)
{
    session_t s;
    memset(&s, 0, sizeof(s));
    strncpy(s.id, id, SESSION_ID_MAX - 1);
    strncpy(s.title, title, SESSION_TITLE_MAX - 1);
    strncpy(s.preview, preview, SESSION_PREVIEW_MAX - 1);
    s.status = status;
    s.updated_at = 1;
    return session_store_add_session(&s);
}

static bool add_message(const char *id, const char *session_id, message_role_t role, const char *text)
{
    message_t m;
    memset(&m, 0, sizeof(m));
    strncpy(m.id, id, SESSION_ID_MAX - 1);
    strncpy(m.session_id, session_id, SESSION_ID_MAX - 1);
    strncpy(m.text, text, MESSAGE_TEXT_MAX - 1);
    m.role = role;
    m.created_at = 1;
    return session_store_add_message(&m);
}

bool mock_session_source_load(void)
{
    session_store_reset();

    if (!add_session("tab5-ui", "Tab5 分栏 UI", SESSION_WORKING, "先把列表和对话做顺")) {
        return false;
    }
    if (!add_message("m1", "tab5-ui", MSG_USER, "左边列表，右边对话，点一下就能切换。")) {
        return false;
    }
    if (!add_message("m2", "tab5-ui", MSG_AGENT, "先用假数据把分栏和触控做顺。")) {
        return false;
    }
    if (!add_message("m3", "tab5-ui", MSG_TOOL, "session_store.select(tab5-ui)")) {
        return false;
    }

    if (!add_session("cursor-bridge", "Cursor Bridge", SESSION_COMPLETED, "hooks 已经能推状态")) {
        return false;
    }
    if (!add_message("m4", "cursor-bridge", MSG_USER, "bridge 现在只盯 Cursor。")) {
        return false;
    }
    if (!add_message("m5", "cursor-bridge", MSG_AGENT, "hooks 和 transcripts 都在跟。")) {
        return false;
    }

    if (!add_session("pet-s3", "T-Display 宠物", SESSION_IDLE, "小屏继续当状态宠物")) {
        return false;
    }
    if (!add_message("m6", "pet-s3", MSG_AGENT, "这块屏没有麦克风，语音放到 Tab5。")) {
        return false;
    }

    if (!add_session("empty-preview", "空预览会话", SESSION_IDLE, "")) {
        return false;
    }
    if (!add_message("m7", "empty-preview", MSG_USER, "这条会话没有预览。")) {
        return false;
    }

    if (!add_session("voice-later", "语音以后再做", SESSION_IDLE, "输入暂未开放")) {
        return false;
    }
    if (!add_message("m8", "voice-later", MSG_AGENT, "这一轮底部只放输入占位。")) {
        return false;
    }

    return session_store_select("tab5-ui");
}