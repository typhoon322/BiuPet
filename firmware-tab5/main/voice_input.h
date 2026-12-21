#pragma once

#include "lvgl.h"

void voice_input_init(void);
void voice_input_bind(lv_obj_t *draft_label);
void voice_input_start(void);
void voice_input_finish(void);
void voice_input_send(void);
const char *voice_input_draft(void);
