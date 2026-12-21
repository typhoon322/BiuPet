#include "device_status.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "bsp/esp-bsp.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_sntp.h"
#include "live_session_source.h"
#include "lvgl.h"
#include "sdkconfig.h"

static const char *TAG = "tab5_status";
static i2c_master_dev_handle_t s_ina;
static i2c_master_dev_handle_t s_rtc;
static bool s_sntp_started = false;

static uint8_t bcd_to_bin(uint8_t value)
{
    return (uint8_t)(((value >> 4) * 10) + (value & 0x0F));
}

static uint8_t bin_to_bcd(uint8_t value)
{
    return (uint8_t)(((value / 10) << 4) | (value % 10));
}

static bool i2c_read_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *data, size_t len)
{
    if (dev == NULL) {
        return false;
    }
    return i2c_master_transmit_receive(dev, &reg, 1, data, len, 50) == ESP_OK;
}

static bool i2c_write_reg(i2c_master_dev_handle_t dev, uint8_t reg, const uint8_t *data, size_t len)
{
    uint8_t buf[8];
    if (dev == NULL || data == NULL || len + 1 > sizeof(buf)) {
        return false;
    }
    buf[0] = reg;
    memcpy(buf + 1, data, len);
    return i2c_master_transmit(dev, buf, len + 1, 50) == ESP_OK;
}

static void apply_timezone(void)
{
    setenv("TZ", "CST-8", 1);
    tzset();
}

static void write_rtc_from_local(const struct tm *local)
{
    if (s_rtc == NULL || local == NULL) {
        return;
    }
    uint8_t raw[7] = {
        bin_to_bcd((uint8_t)local->tm_sec),
        bin_to_bcd((uint8_t)local->tm_min),
        bin_to_bcd((uint8_t)local->tm_hour),
        (uint8_t)(1u << local->tm_wday),
        bin_to_bcd((uint8_t)local->tm_mday),
        bin_to_bcd((uint8_t)(local->tm_mon + 1)),
        bin_to_bcd((uint8_t)((local->tm_year + 1900) % 100)),
    };
    i2c_write_reg(s_rtc, 0x10, raw, sizeof(raw));
}

static void on_sntp_sync(struct timeval *tv)
{
    (void)tv;
    time_t now = time(NULL);
    struct tm local;
    if (localtime_r(&now, &local) != NULL) {
        write_rtc_from_local(&local);
        ESP_LOGI(TAG, "clock synced Asia/Shanghai %02d:%02d", local.tm_hour, local.tm_min);
    }
}

void device_status_init(void)
{
    apply_timezone();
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

void device_status_start_clock(void)
{
    apply_timezone();
    if (s_sntp_started) {
        return;
    }
    esp_sntp_setoperatingmode(ESP_SNTP_OPMODE_POLL);
    esp_sntp_setservername(0, "ntp.aliyun.com");
    esp_sntp_set_time_sync_notification_cb(on_sntp_sync);
    esp_sntp_init();
    s_sntp_started = true;
}

int device_status_battery_percent(void)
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

bool device_status_bt_connected(void)
{
#if defined(CONFIG_BT_ENABLED) && CONFIG_BT_ENABLED
    return false;
#else
    return false;
#endif
}

void device_status_format(char *wifi, int wifi_len, char *bt, int bt_len,
                          char *battery, int battery_len, char *time_out, int time_len)
{
    snprintf(wifi, wifi_len, "%s", LV_SYMBOL_WIFI);
    snprintf(bt, bt_len, "%s", LV_SYMBOL_BLUETOOTH);

    int pct = device_status_battery_percent();
    if (pct < 0) {
        snprintf(battery, battery_len, "%s", LV_SYMBOL_BATTERY_EMPTY);
    } else if (pct >= 80) {
        snprintf(battery, battery_len, "%s", LV_SYMBOL_BATTERY_FULL);
    } else if (pct >= 55) {
        snprintf(battery, battery_len, "%s", LV_SYMBOL_BATTERY_3);
    } else if (pct >= 30) {
        snprintf(battery, battery_len, "%s", LV_SYMBOL_BATTERY_2);
    } else if (pct >= 10) {
        snprintf(battery, battery_len, "%s", LV_SYMBOL_BATTERY_1);
    } else {
        snprintf(battery, battery_len, "%s", LV_SYMBOL_BATTERY_EMPTY);
    }

    time_t now = time(NULL);
    struct tm local;
    if (now > 1700000000 && localtime_r(&now, &local) != NULL) {
        snprintf(time_out, time_len, "%02d:%02d", local.tm_hour, local.tm_min);
        return;
    }
    if (!read_rtc_hhmm(time_out, time_len)) {
        snprintf(time_out, time_len, "--:--");
    }
}
