#pragma once

#include <stdint.h>

#define SESSION_MAX 8
#define MESSAGE_MAX 32
#define SESSION_ID_MAX 32
#define SESSION_TITLE_MAX 64
#define SESSION_PREVIEW_MAX 96
#define MESSAGE_TEXT_MAX 512

typedef enum {
    SESSION_WORKING = 0,
    SESSION_COMPLETED = 1,
    SESSION_IDLE = 2,
} session_status_t;

typedef enum {
    MSG_USER = 0,
    MSG_AGENT = 1,
    MSG_TOOL = 2,
} message_role_t;

typedef struct {
    char id[SESSION_ID_MAX];
    char title[SESSION_TITLE_MAX];
    session_status_t status;
    uint32_t updated_at;
    char preview[SESSION_PREVIEW_MAX];
} session_t;

typedef struct {
    char id[SESSION_ID_MAX];
    char session_id[SESSION_ID_MAX];
    message_role_t role;
    char text[MESSAGE_TEXT_MAX];
    uint32_t created_at;
} message_t;