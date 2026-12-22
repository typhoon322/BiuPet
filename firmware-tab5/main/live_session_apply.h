#pragma once

#include <stdbool.h>

bool live_session_apply_json(const char *json);
bool live_session_json_unchanged(const char *json);
const char *live_session_link_status(void);
void live_session_set_link_status(const char *status);
