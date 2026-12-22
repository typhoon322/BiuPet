#pragma once

#include <stdbool.h>
#include "session_types.h"

int live_session_source_list(session_t *out, int max);
int live_session_source_messages(const char *session_id, message_t *out, int max);
void live_session_source_start(void);
bool live_session_source_take_dirty(void);
bool live_session_source_wifi_connected(void);
const char *live_session_mac_host(void);
int live_session_mac_port(void);
