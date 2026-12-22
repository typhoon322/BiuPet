#include "tab5_keyboard.h"

#include <string.h>
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "voice_input.h"

static const char *TAG = "tab5_kbd";

#define KB_ADDR 0x6D
#define KB_SDA GPIO_NUM_0
#define KB_SCL GPIO_NUM_1
#define KB_INT GPIO_NUM_50
#define KB_REG_INT_CFG 0x00
#define KB_REG_INT_STA 0x01
#define KB_REG_EVENT_NUM 0x02
#define KB_REG_MODE 0x10
#define KB_REG_CHAR_LEN 0x40
#define KB_REG_CHAR_EVENT 0x50
#define KB_MODE_CHAR 2

static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_dev;

static bool kb_write(uint8_t reg, uint8_t value)
{
    uint8_t buf[2] = {reg, value};
    return i2c_master_transmit(s_dev, buf, sizeof(buf), 50) == ESP_OK;
}

static bool kb_read(uint8_t reg, uint8_t *data, size_t len)
{
    return i2c_master_transmit_receive(s_dev, &reg, 1, data, len, 50) == ESP_OK;
}

static void handle_chars(const char *text, int len)
{
    if (text == NULL || len <= 0) {
        return;
    }
    if ((len == 1 && (text[0] == '\b' || (unsigned char)text[0] == 0x7F)) ||
        strcmp(text, "Backspace") == 0 || strcmp(text, "Delete") == 0) {
        voice_input_backspace();
        return;
    }
    if ((len == 1 && (text[0] == '\r' || text[0] == '\n')) || strcmp(text, "Enter") == 0) {
        voice_input_send();
        return;
    }
    if (len == 1 && text[0] == '\t') {
        voice_input_type(" ");
        return;
    }
    if (len == 1 && (unsigned char)text[0] < 0x20) {
        return;
    }
    if (len > 2 && text[0] >= 'A' && text[0] <= 'Z') {
        return;
    }
    voice_input_type(text);
}

static void poll_events(void)
{
    uint8_t count = 0;
    if (!kb_read(KB_REG_EVENT_NUM, &count, 1) || count == 0) {
        uint8_t sta = 0;
        kb_read(KB_REG_INT_STA, &sta, 1);
        kb_write(KB_REG_INT_STA, 0);
        return;
    }
    if (count > 32) {
        count = 32;
    }
    for (uint8_t i = 0; i < count; i++) {
        uint8_t len = 0;
        if (!kb_read(KB_REG_CHAR_LEN, &len, 1) || len == 0) {
            break;
        }
        if (len > 9) {
            len = 9;
        }
        uint8_t buf[16] = {0};
        if (!kb_read(KB_REG_CHAR_EVENT, buf, (size_t)len + 1)) {
            break;
        }
        char text[12];
        memcpy(text, &buf[1], len);
        text[len] = '\0';
        handle_chars(text, len);
    }
    kb_write(KB_REG_INT_STA, 0);
}

static void keyboard_task(void *arg)
{
    (void)arg;
    while (true) {
        poll_events();
        vTaskDelay(pdMS_TO_TICKS(30));
    }
}

void tab5_keyboard_start(void)
{
    gpio_config_t irq = {
        .pin_bit_mask = 1ULL << KB_INT,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&irq);

    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = KB_SDA,
        .scl_io_num = KB_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    if (i2c_new_master_bus(&bus_cfg, &s_bus) != ESP_OK) {
        ESP_LOGW(TAG, "keyboard i2c bus failed");
        return;
    }
    i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = KB_ADDR,
        .scl_speed_hz = 100000,
    };
    if (i2c_master_bus_add_device(s_bus, &dev_cfg, &s_dev) != ESP_OK) {
        ESP_LOGW(TAG, "keyboard i2c device failed");
        return;
    }
    uint8_t version = 0;
    if (!kb_read(0xFE, &version, 1)) {
        ESP_LOGW(TAG, "keyboard not found at 0x6D");
        return;
    }
    kb_write(KB_REG_MODE, KB_MODE_CHAR);
    kb_write(KB_REG_INT_CFG, 0x04);
    kb_write(KB_REG_INT_STA, 0);
    ESP_LOGI(TAG, "keyboard ready version=%u", version);
    xTaskCreate(keyboard_task, "tab5_kbd", 4096, NULL, 4, NULL);
}
