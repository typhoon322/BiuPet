#include "device_status.h"

#include <stdio.h>
#include <string.h>
#include <time.h>
#include "bsp/esp-bsp.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "live_session_source.h"

static const char *TAG = "tab5_status";
static i2c_master_dev_handle_t s_ina;
static i2c_master_dev_handle_t s_rtc;
static bool s_bt_on = false;

static uint8_t bcd_to_bin(uint8_t value)
{
    return (uint8_t)(((value >> 4) * 10) + (value & 0x0F));
}

static bool i2c_read_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *data, size_t len)
{
    if (dev == NULL) {
        return false;
    }
    return i2c_master_transmit_receive(dev, &reg, 1, data, len, 50) == ESP_OK;
}

void device_status_init(void)
{
    i2c_master_bus_handle_t bus = bsp_i2c_get_handle();
    if (bus == NULL) {
        ESP_LOGW(TAG, "i2c bus missing");
        return;
    }

    i2c_device_config_t ina_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = 0x41,
        .scl_speed_hz = 400000,
    };
    if (i2c_master_bus_add_device(bus, &ina_cfg, &s_ina) != ESP_OK) {
        s_ina = NULL;
    }

    i2c_device_config_t rtc_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = 0x32,
        .scl_speed_hz = 400000,
    };
    if (i2c_master_bus_add_device(bus, &rtc_cfg, &s_rtc) != ESP_OK) {
        s_rtc = NULL;
    }
}

static int read_battery_percent(void)
{
    uint8_t raw[2];
    if (!i2c_read_reg(s_ina, 0x02, raw, sizeof(raw))) {
        return -1;
    }
    uint16_t counts = (uint16_t)((raw[0] << 8) | raw[1]);
    int mv = (int)(((counts >> 3) * 125) / 100);  // INA226 bus voltage, 1.25 mV LSB
    if (mv < 5000) {
        return -1;
    }
    const int empty_mv = 6600;
    const int full_mv = 8200;
    if (mv <= empty_mv) {
        return 0;
    }
    if (mv >= full_mv) {
        return 100;
    }
    return (mv - empty_mv) * 100 / (full_mv - empty_mv);
}

static bool read_rtc_hhmm(char *out, int out_len)
{
    uint8_t raw[3];
    if (!i2c_read_reg(s_rtc, 0x10, raw, sizeof(raw))) {
        return false;
    }
    int minute = bcd_to_bin(raw[1] & 0x7F);
    int hour = bcd_to_bin(raw[2] & 0x3F);
    if (hour > 23 || minute > 59) {
        return false;
    }
    snprintf(out, out_len, "%02d:%02d", hour, minute);
    return true;
}

bool device_status_wifi_connected(void)
{
    return live_session_source_wifi_connected();
}

void device_status_format(char *wifi, int wifi_len, char *bt, int bt_len,
                          char *battery, int battery_len, char *time_out, int time_len)
{
    snprintf(wifi, wifi_len, device_status_wifi_connected() ? "Wi-Fi 已连接" : "Wi-Fi 未连接");
    snprintf(bt, bt_len, s_bt_on ? "蓝牙开" : "蓝牙关");

    int pct = read_battery_percent();
    if (pct < 0) {
        snprintf(battery, battery_len, "电池 --");
    } else {
        snprintf(battery, battery_len, "电池 %d%%", pct);
    }

    if (!read_rtc_hhmm(time_out, time_len)) {
        time_t now = time(NULL);
        struct tm local;
        if (now > 1700000000 && localtime_r(&now, &local) != NULL) {
            snprintf(time_out, time_len, "%02d:%02d", local.tm_hour, local.tm_min);
        } else {
            snprintf(time_out, time_len, "--:--");
        }
    }
}
