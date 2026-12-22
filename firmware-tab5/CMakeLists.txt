cmake_minimum_required(VERSION 3.16)

set(TAB5_SECRETS_H "${CMAKE_CURRENT_LIST_DIR}/../../../firmware/src/config/secrets.h")
if(NOT EXISTS "${TAB5_SECRETS_H}")
    set(TAB5_SECRETS_H "/Users/yanx/ESP32/CodexPet/firmware/src/config/secrets.h")
endif()
if(NOT DEFINED TAB5_MAC_HOST OR TAB5_MAC_HOST STREQUAL "")
    set(TAB5_MAC_HOST "192.168.50.11")
endif()
execute_process(
    COMMAND python3 "${CMAKE_CURRENT_LIST_DIR}/tools/gen_wifi_secrets.py"
            --secrets "${TAB5_SECRETS_H}"
            --out "${CMAKE_CURRENT_LIST_DIR}/main/wifi_secrets.h"
            --mac-host "${TAB5_MAC_HOST}"
    RESULT_VARIABLE TAB5_SECRETS_RC
)
if(NOT TAB5_SECRETS_RC EQUAL 0)
    message(FATAL_ERROR "Wi-Fi credentials missing from local secrets file")
endif()

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(tab5_conversation_ui)
