#include "live_session_source.h"

int live_session_source_list(session_t *out, int max)
{
    (void)out;
    (void)max;
    return 0;
}

int live_session_source_messages(const char *session_id, message_t *out, int max)
{
    (void)session_id;
    (void)out;
    (void)max;
    return 0;
}

#ifndef ESP_PLATFORM

void live_session_source_start(void)
{
}

bool live_session_source_take_dirty(void)
{
    return false;
}

bool live_session_source_wifi_connected(void)
{
    return false;
}

const char *live_session_mac_host(void)
{
    return "127.0.0.1";
}

int live_session_mac_port(void)
{
    return 17385;
}

#else

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bsp/esp-bsp.h"
#include "esp_event.h"
#include "esp_hosted.h"
#include "esp_http_client.h"
#include "esp_http_server.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "device_status.h"
#include "live_session_apply.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"
#include "wifi_secrets.h"

static const char *TAG = "tab5_live";
static const int WIFI_CONNECTED_BIT = BIT0;
static EventGroupHandle_t s_wifi_events;
static volatile bool s_dirty = false;
static char *s_pending = NULL;
static char s_mac_host[16] = TAB5_MAC_HOST;
static int s_mac_port = TAB5_MAC_PORT;
static volatile bool s_wifi_up = false;
static volatile uint32_t s_last_push_ms = 0;
static httpd_handle_t s_push_server = NULL;
static const size_t SNAPSHOT_CAP = 64 * 1024;

bool live_session_source_wifi_connected(void)
{
    return s_wifi_up;
}

const char *live_session_mac_host(void)
{
    return s_mac_host;
}

int live_session_mac_port(void)
{
    return s_mac_port;
}

bool live_session_source_take_dirty(void)
{
    if (s_pending != NULL) {
        if (live_session_json_unchanged(s_pending)) {
            free(s_pending);
            s_pending = NULL;
        } else if (live_session_apply_json(s_pending)) {
            ESP_LOGI(TAG, "snapshot applied status=%s", live_session_link_status());
            free(s_pending);
            s_pending = NULL;
            s_dirty = true;
        } else {
            ESP_LOGW(TAG, "snapshot parse failed");
            free(s_pending);
            s_pending = NULL;
            s_dirty = true;
        }
    }
    if (!s_dirty) {
        return false;
    }
    s_dirty = false;
    return true;
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    (void)data;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(s_wifi_events, WIFI_CONNECTED_BIT);
        s_wifi_up = false;
        live_session_set_link_status("正在连接");
        s_dirty = true;
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        s_wifi_up = true;
        xEventGroupSetBits(s_wifi_events, WIFI_CONNECTED_BIT);
        device_status_start_clock();
    }
}

static bool wifi_start(void)
{
    esp_err_t nvs = nvs_flash_init();
    if (nvs == ESP_ERR_NVS_NO_FREE_PAGES || nvs == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        nvs = nvs_flash_init();
    }
    if (nvs != ESP_OK) {
        ESP_LOGE(TAG, "nvs init failed: %s", esp_err_to_name(nvs));
        return false;
    }

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    bsp_feature_enable(BSP_FEATURE_WIFI, true);
    vTaskDelay(pdMS_TO_TICKS(1500));

    if (esp_hosted_init() != ESP_OK) {
        ESP_LOGE(TAG, "hosted init failed");
        return false;
    }

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    if (esp_wifi_init(&cfg) != ESP_OK) {
        ESP_LOGE(TAG, "wifi init failed");
        return false;
    }

    s_wifi_events = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL));

    wifi_config_t wifi_config;
    memset(&wifi_config, 0, sizeof(wifi_config));
    strncpy((char *)wifi_config.sta.ssid, TAB5_WIFI_SSID, sizeof(wifi_config.sta.ssid) - 1);
    strncpy((char *)wifi_config.sta.password, TAB5_WIFI_PASS, sizeof(wifi_config.sta.password) - 1);
    wifi_config.sta.threshold.authmode = WIFI_AUTH_WPA_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_LOGI(TAG, "wifi sta start");
    return true;
}

static bool discover_mac(void)
{
    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock < 0) {
        return false;
    }
    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    struct timeval tv = {.tv_sec = 1, .tv_usec = 0};
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    struct sockaddr_in dest;
    memset(&dest, 0, sizeof(dest));
    dest.sin_family = AF_INET;
    dest.sin_port = htons(TAB5_DISCOVERY_PORT);
    dest.sin_addr.s_addr = htonl(INADDR_BROADCAST);
    const char *query = "TAB5SNAP?";
    if (sendto(sock, query, strlen(query), 0, (struct sockaddr *)&dest, sizeof(dest)) < 0) {
        close(sock);
        return false;
    }

    char reply[96];
    struct sockaddr_in from;
    socklen_t from_len = sizeof(from);
    int n = recvfrom(sock, reply, sizeof(reply) - 1, 0, (struct sockaddr *)&from, &from_len);
    close(sock);
    if (n <= 0) {
        return false;
    }
    reply[n] = '\0';
    char host[16];
    int port = 0;
    if (sscanf(reply, "TAB5SNAP %15s %d", host, &port) != 2 || port <= 0) {
        return false;
    }
    strncpy(s_mac_host, host, sizeof(s_mac_host) - 1);
    s_mac_host[sizeof(s_mac_host) - 1] = '\0';
    s_mac_port = port;
    ESP_LOGI(TAG, "discovered mac %s:%d", s_mac_host, s_mac_port);
    return true;
}

static bool fetch_snapshot(char *buf, size_t cap)
{
    char url[96];
    snprintf(url, sizeof(url), "http://%s:%d/tab5/snapshot", s_mac_host, s_mac_port);
    esp_http_client_config_t cfg = {
        .url = url,
        .timeout_ms = 12000,
        .buffer_size = 1024,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (client == NULL) {
        return false;
    }
    bool ok = false;
    if (esp_http_client_open(client, 0) == ESP_OK) {
        int content = esp_http_client_fetch_headers(client);
        int status = esp_http_client_get_status_code(client);
        if (status == 200) {
            (void)content;
            int total = 0;
            while (total + 1 < (int)cap) {
                int got = esp_http_client_read(client, buf + total, (int)cap - 1 - total);
                if (got <= 0) {
                    break;
                }
                total += got;
            }
            buf[total] = '\0';
            ok = total > 0 && buf[0] == '{';
        }
    }
    esp_http_client_close(client);
    esp_http_client_cleanup(client);
    return ok;
}

static void store_snapshot(const char *json)
{
    if (json == NULL || json[0] != '{') {
        return;
    }
    char *copy = malloc(strlen(json) + 1);
    if (copy == NULL) {
        return;
    }
    strcpy(copy, json);
    bsp_display_lock(0);
    free(s_pending);
    s_pending = copy;
    bsp_display_unlock();
}

static esp_err_t push_handler(httpd_req_t *req)
{
    int total = req->content_len;
    if (total <= 1 || total >= (int)SNAPSHOT_CAP) {
        httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "bad snapshot");
        return ESP_FAIL;
    }
    char *buf = heap_caps_malloc((size_t)total + 1, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (buf == NULL) {
        buf = malloc((size_t)total + 1);
    }
    if (buf == NULL) {
        httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "no mem");
        return ESP_FAIL;
    }
    int got = 0;
    while (got < total) {
        int n = httpd_req_recv(req, buf + got, total - got);
        if (n <= 0) {
            free(buf);
            return ESP_FAIL;
        }
        got += n;
    }
    buf[total] = '\0';
    store_snapshot(buf);
    free(buf);
    s_last_push_ms = (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
    httpd_resp_sendstr(req, "ok");
    return ESP_OK;
}

static void start_push_server(void)
{
    if (s_push_server != NULL) {
        return;
    }
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.server_port = 17387;
    cfg.ctrl_port = 17388;
    cfg.stack_size = 8192;
    cfg.lru_purge_enable = true;
    if (httpd_start(&s_push_server, &cfg) != ESP_OK) {
        ESP_LOGW(TAG, "push server start failed");
        s_push_server = NULL;
        return;
    }
    httpd_uri_t uri = {
        .uri = "/tab5/push",
        .method = HTTP_POST,
        .handler = push_handler,
        .user_ctx = NULL,
    };
    httpd_register_uri_handler(s_push_server, &uri);
    ESP_LOGI(TAG, "push server on 17387");
}

static void live_pull_task(void *arg)
{
    (void)arg;
    const size_t cap = SNAPSHOT_CAP;
    char *buf = heap_caps_malloc(cap, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (buf == NULL) {
        buf = malloc(cap);
    }
    if (buf == NULL) {
        ESP_LOGE(TAG, "no buffer for live snapshots");
        vTaskDelete(NULL);
        return;
    }

    live_session_set_link_status("正在连接");
    s_dirty = true;
    if (!wifi_start()) {
        live_session_set_link_status("等待 Wi-Fi");
        s_dirty = true;
        vTaskDelete(NULL);
        return;
    }

    ESP_LOGI(TAG, "waiting for Mac Wi-Fi snapshots");
    while (true) {
        EventBits_t bits = xEventGroupWaitBits(
            s_wifi_events, WIFI_CONNECTED_BIT, pdFALSE, pdTRUE, pdMS_TO_TICKS(8000));
        if ((bits & WIFI_CONNECTED_BIT) == 0) {
            live_session_set_link_status("正在连接");
            s_dirty = true;
            continue;
        }
        start_push_server();
        device_status_start_clock();
        if (!discover_mac()) {
            strncpy(s_mac_host, TAB5_MAC_HOST, sizeof(s_mac_host) - 1);
            s_mac_port = TAB5_MAC_PORT;
        }
        uint32_t now_ms = (uint32_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
        bool need_fallback = s_last_push_ms == 0 || (now_ms - s_last_push_ms) > 8000;
        if (need_fallback) {
            if (fetch_snapshot(buf, cap)) {
                store_snapshot(buf);
            } else if (s_last_push_ms == 0) {
                live_session_set_link_status("等待 Mac");
                s_dirty = true;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

void live_session_source_start(void)
{
    xTaskCreate(live_pull_task, "tab5_live", 8192, NULL, 4, NULL);
}

#endif
