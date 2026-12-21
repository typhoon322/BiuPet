#pragma once

#include <stdbool.h>
#include "session_types.h"

void session_store_reset(void);
bool session_store_add_session(const session_t *session);
bool session_store_add_message(const message_t *message);
int session_store_list(session_t *out, int max);
bool session_store_select(const char *id);
const session_t *session_store_current(void);
int session_store_messages(const char *session_id, message_t *out, int max);