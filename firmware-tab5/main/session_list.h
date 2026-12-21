#pragma once

#include "lvgl.h"

typedef void (*session_list_select_cb_t)(const char *session_id);

lv_obj_t *session_list_create(lv_obj_t *parent, session_list_select_cb_t on_select);
void session_list_refresh(lv_obj_t *list);
