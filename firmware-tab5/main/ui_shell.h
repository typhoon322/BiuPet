#pragma once

#include <stdbool.h>
#include "lvgl.h"

typedef struct {
    lv_obj_t *root;
    lv_obj_t *top_bar;
    lv_obj_t *status_label;
    lv_obj_t *wifi_label;
    lv_obj_t *bt_label;
    lv_obj_t *battery_label;
    lv_obj_t *time_label;
    lv_obj_t *list_pane;
    lv_obj_t *chat_pane;
} ui_shell_t;

ui_shell_t *ui_shell_create(lv_obj_t *screen);
void ui_shell_set_status(ui_shell_t *shell, const char *status);
void ui_shell_set_device_status(ui_shell_t *shell, const char *wifi, const char *bt,
                                const char *battery, const char *time);
