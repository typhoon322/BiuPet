#pragma once

#include <stdbool.h>

void device_status_init(void);
void device_status_start_clock(void);
void device_status_format(char *wifi, int wifi_len, char *bt, int bt_len,
                          char *battery, int battery_len, char *time, int time_len);
bool device_status_wifi_connected(void);
bool device_status_bt_connected(void);
int device_status_battery_percent(void);
