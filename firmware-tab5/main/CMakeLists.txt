execute_process(
    COMMAND python3 "${CMAKE_CURRENT_LIST_DIR}/../tools/patch_hosted_autoload.py"
    RESULT_VARIABLE TAB5_HOSTED_PATCH_RC
)
if(NOT TAB5_HOSTED_PATCH_RC EQUAL 0)
    message(FATAL_ERROR "failed to defer ESP-Hosted constructor init")
endif()

idf_component_register(
    SRCS
        "app_main.c"
        "session_store.c"
        "mock_session_source.c"
        "live_session_source.c"
        "live_session_apply.c"
        "theme.c"
        "ui_shell.c"
        "font_cjk_18.c"
        "device_status.c"
        "session_list.c"
        "conversation_view.c"
        "markdown.c"
        "audio_cue.c"
        "voice_input.c"
        "tab5_keyboard.c"
    INCLUDE_DIRS "."
    REQUIRES
        m5stack_tab5
        lvgl
        json
        nvs_flash
        esp_wifi
        esp_hosted
        esp_netif
        esp_event
        esp_http_client
        esp_http_server
        esp_driver_i2c
        esp_driver_gpio
        esp_codec_dev
        lwip
)
