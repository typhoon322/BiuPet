#pragma once

#include "lvgl.h"

lv_obj_t *conversation_view_create(lv_obj_t *parent);
void conversation_view_refresh(lv_obj_t *view);
void conversation_view_refresh_current(void);
