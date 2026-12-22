# Tab5 Conversation UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Tab5 landscape split-pane UI prototype that shows a session list and the current conversation together, switches sessions on tap, and is driven by mock data behind a store that can later accept live Cursor sessions.

**Architecture:** New ESP-IDF project `firmware-tab5/` uses `espressif/m5stack_tab5` + LVGL. Portable C `session_store` owns sessions/messages and is host-tested. LVGL views (`ui_shell`, `session_list`, `conversation_view`) only read the store. `mock_session_source` fills the store at boot; `live_session_source` is a stub that returns empty lists. Existing `firmware/` and `bridge/` stay untouched.

**Tech Stack:** ESP-IDF 5.4.2 at `~/esp/esp-idf`, target `esp32p4`, BSP `espressif/m5stack_tab5`, LVGL 9, host tests compiled with `clang`.

**Spec:** `docs/superpowers/specs/2026-12-19-tab5-conversation-ui-design.md`

**Do not modify:** `firmware/`, `bridge/`, `tests/test_cursor_*.py`

**Commit rule:** Only commit when the user explicitly asks. Plan commit steps are optional until then.

---

## File structure

| File | Responsibility |
|---|---|
| `firmware-tab5/CMakeLists.txt` | ESP-IDF project root |
| `firmware-tab5/sdkconfig.defaults` | P4, 16MB flash, PSRAM |
| `firmware-tab5/main/CMakeLists.txt` | App sources and include dirs |
| `firmware-tab5/main/idf_component.yml` | BSP dependency |
| `firmware-tab5/main/session_types.h` | Session / Message types and limits |
| `firmware-tab5/main/session_store.h` | Store API |
| `firmware-tab5/main/session_store.c` | In-memory store, select, sanitize |
| `firmware-tab5/main/mock_session_source.h` | Mock loader API |
| `firmware-tab5/main/mock_session_source.c` | 5 fake sessions and messages |
| `firmware-tab5/main/live_session_source.h` | Live stub API |
| `firmware-tab5/main/live_session_source.c` | Returns empty lists, no network |
| `firmware-tab5/main/theme.h` | Colors, sizes, UI strings |
| `firmware-tab5/main/theme.c` | Font pointer |
| `firmware-tab5/main/ui_shell.h` | Shell create / refresh |
| `firmware-tab5/main/ui_shell.c` | Top bar + split layout |
| `firmware-tab5/main/session_list.h` | List view API |
| `firmware-tab5/main/session_list.c` | Left list, tap, scroll |
| `firmware-tab5/main/conversation_view.h` | Conversation view API |
| `firmware-tab5/main/conversation_view.c` | Right message stream |
| `firmware-tab5/main/font_cjk_16.c` | LVGL CJK font |
| `firmware-tab5/main/app_main.c` | BSP init, landscape, boot UI |
| `firmware-tab5/host_test/Makefile` | Host test build |
| `firmware-tab5/host_test/test_session_store.c` | Store unit tests |
| `firmware-tab5/README.md` | Build / flash / restore notes |
| `.gitignore` | Ignore `firmware-tab5/build/` and managed components |

---

### Task 1: Host-tested session store

**Files:**
- Create: `firmware-tab5/main/session_types.h`
- Create: `firmware-tab5/main/session_store.h`
- Create: `firmware-tab5/main/session_store.c`
- Create: `firmware-tab5/host_test/test_session_store.c`
- Create: `firmware-tab5/host_test/Makefile`

- [ ] **Step 1: Write the failing host tests**

Create `firmware-tab5/host_test/test_session_store.c`:

```c
#include <stdio.h>
#include <string.h>
#include "../main/session_store.h"

static int g_fails = 0;

#define CHECK(cond) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        g_fails++; \
    } \
} while (0)

static session_t make_session(const char *id, const char *title, session_status_t status)
{
    session_t s;
    memset(&s, 0, sizeof(s));
    strncpy(s.id, id, SESSION_ID_MAX - 1);
    strncpy(s.title, title, SESSION_TITLE_MAX - 1);
    s.status = status;
    s.updated_at = 100;
    strncpy(s.preview, "preview", SESSION_PREVIEW_MAX - 1);
    return s;
}

static message_t make_message(const char *id, const char *session_id, message_role_t role, const char *text)
{
    message_t m;
    memset(&m, 0, sizeof(m));
    strncpy(m.id, id, SESSION_ID_MAX - 1);
    strncpy(m.session_id, session_id, SESSION_ID_MAX - 1);
    m.role = role;
    strncpy(m.text, text, MESSAGE_TEXT_MAX - 1);
    m.created_at = 101;
    return m;
}

static void test_empty_store(void)
{
    session_store_reset();
    session_t out[SESSION_MAX];
    CHECK(session_store_list(out, SESSION_MAX) == 0);
    CHECK(session_store_current() == NULL);
    CHECK(session_store_select("missing") == false);
}

static void test_select_and_messages(void)
{
    session_store_reset();
    session_t a = make_session("s1", "Alpha", SESSION_WORKING);
    session_t b = make_session("s2", "Beta", SESSION_IDLE);
    CHECK(session_store_add_session(&a) == true);
    CHECK(session_store_add_session(&b) == true);

    message_t m1 = make_message("m1", "s1", MSG_USER, "hello");
    message_t m2 = make_message("m2", "s2", MSG_AGENT, "world");
    CHECK(session_store_add_message(&m1) == true);
    CHECK(session_store_add_message(&m2) == true);

    CHECK(session_store_select("s1") == true);
    CHECK(session_store_current() != NULL);
    CHECK(strcmp(session_store_current()->id, "s1") == 0);

    message_t msgs[MESSAGE_MAX];
    CHECK(session_store_messages("s1", msgs, MESSAGE_MAX) == 1);
    CHECK(strcmp(msgs[0].text, "hello") == 0);

    CHECK(session_store_select("nope") == false);
    CHECK(strcmp(session_store_current()->id, "s1") == 0);
}

static void test_missing_fields(void)
{
    session_store_reset();
    session_t s = make_session("s1", "", SESSION_COMPLETED);
    s.preview[0] = '\0';
    CHECK(session_store_add_session(&s) == true);
    CHECK(session_store_select("s1") == true);
    CHECK(strcmp(session_store_current()->title, "(无标题)") == 0);

    message_t bad;
    memset(&bad, 0, sizeof(bad));
    strncpy(bad.id, "m1", SESSION_ID_MAX - 1);
    strncpy(bad.session_id, "s1", SESSION_ID_MAX - 1);
    bad.role = MSG_TOOL;
    CHECK(session_store_add_message(&bad) == true);

    message_t msgs[MESSAGE_MAX];
    CHECK(session_store_messages("s1", msgs, MESSAGE_MAX) == 1);
    CHECK(strcmp(msgs[0].text, "(空消息)") == 0);

    message_t no_id;
    memset(&no_id, 0, sizeof(no_id));
    strncpy(no_id.session_id, "s1", SESSION_ID_MAX - 1);
    CHECK(session_store_add_message(&no_id) == false);
}

int main(void)
{
    test_empty_store();
    test_select_and_messages();
    test_missing_fields();
    if (g_fails) {
        fprintf(stderr, "%d checks failed\n", g_fails);
        return 1;
    }
    printf("all session_store tests passed\n");
    return 0;
}
```

Create `firmware-tab5/host_test/Makefile`:

```make
CC ?= clang
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -I../main
SRC = test_session_store.c ../main/session_store.c

.PHONY: test clean
test: test_session_store
	./test_session_store

test_session_store: $(SRC) ../main/session_store.h ../main/session_types.h
	$(CC) $(CFLAGS) -o $@ $(SRC)

clean:
	rm -f test_session_store
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `make -C firmware-tab5/host_test test`

Expected: FAIL because `session_store.h` / `session_store.c` do not exist yet.

- [ ] **Step 3: Write the store headers and implementation**

Create `firmware-tab5/main/session_types.h`:

```c
#pragma once

#include <stdint.h>

#define SESSION_MAX 8
#define MESSAGE_MAX 32
#define SESSION_ID_MAX 32
#define SESSION_TITLE_MAX 64
#define SESSION_PREVIEW_MAX 96
#define MESSAGE_TEXT_MAX 512

typedef enum {
    SESSION_WORKING = 0,
    SESSION_COMPLETED = 1,
    SESSION_IDLE = 2,
} session_status_t;

typedef enum {
    MSG_USER = 0,
    MSG_AGENT = 1,
    MSG_TOOL = 2,
} message_role_t;

typedef struct {
    char id[SESSION_ID_MAX];
    char title[SESSION_TITLE_MAX];
    session_status_t status;
    uint32_t updated_at;
    char preview[SESSION_PREVIEW_MAX];
} session_t;

typedef struct {
    char id[SESSION_ID_MAX];
    char session_id[SESSION_ID_MAX];
    message_role_t role;
    char text[MESSAGE_TEXT_MAX];
    uint32_t created_at;
} message_t;
```

Create `firmware-tab5/main/session_store.h`:

```c
#pragma once

#include <stdbool.h>
#include "session_types.h"

void session_store_reset(void);
bool session_store_add_session(const session_t *session);
bool session_store_add_message(const message_t *message);
int session_store_list(session_t *out, int max);
bool session_store_select(const char *id);
const session_t *session_store_current(void);
int session_store_messages(const char *session_id, message_t *out, int max);
```

Create `firmware-tab5/main/session_store.c`:

```c
#include "session_store.h"

#include <string.h>

static session_t s_sessions[SESSION_MAX];
static int s_session_count = 0;
static message_t s_messages[MESSAGE_MAX];
static int s_message_count = 0;
static int s_current = -1;

static void copy_trunc(char *dst, size_t dst_size, const char *src)
{
    if (dst_size == 0) {
        return;
    }
    if (src == NULL) {
        dst[0] = '\0';
        return;
    }
    strncpy(dst, src, dst_size - 1);
    dst[dst_size - 1] = '\0';
}

static int find_session(const char *id)
{
    if (id == NULL || id[0] == '\0') {
        return -1;
    }
    for (int i = 0; i < s_session_count; i++) {
        if (strcmp(s_sessions[i].id, id) == 0) {
            return i;
        }
    }
    return -1;
}

void session_store_reset(void)
{
    memset(s_sessions, 0, sizeof(s_sessions));
    memset(s_messages, 0, sizeof(s_messages));
    s_session_count = 0;
    s_message_count = 0;
    s_current = -1;
}

bool session_store_add_session(const session_t *session)
{
    if (session == NULL || session->id[0] == '\0' || s_session_count >= SESSION_MAX) {
        return false;
    }
    if (find_session(session->id) >= 0) {
        return false;
    }
    session_t copy = *session;
    copy.id[SESSION_ID_MAX - 1] = '\0';
    copy.title[SESSION_TITLE_MAX - 1] = '\0';
    copy.preview[SESSION_PREVIEW_MAX - 1] = '\0';
    if (copy.title[0] == '\0') {
        copy_trunc(copy.title, sizeof(copy.title), "(无标题)");
    }
    s_sessions[s_session_count++] = copy;
    return true;
}

bool session_store_add_message(const message_t *message)
{
    if (message == NULL || message->id[0] == '\0' || message->session_id[0] == '\0') {
        return false;
    }
    if (s_message_count >= MESSAGE_MAX || find_session(message->session_id) < 0) {
        return false;
    }
    message_t copy = *message;
    copy.id[SESSION_ID_MAX - 1] = '\0';
    copy.session_id[SESSION_ID_MAX - 1] = '\0';
    copy.text[MESSAGE_TEXT_MAX - 1] = '\0';
    if (copy.role != MSG_USER && copy.role != MSG_AGENT && copy.role != MSG_TOOL) {
        copy.role = MSG_AGENT;
    }
    if (copy.text[0] == '\0') {
        copy_trunc(copy.text, sizeof(copy.text), "(空消息)");
    }
    s_messages[s_message_count++] = copy;
    return true;
}

int session_store_list(session_t *out, int max)
{
    if (out == NULL || max <= 0) {
        return 0;
    }
    int n = s_session_count < max ? s_session_count : max;
    for (int i = 0; i < n; i++) {
        out[i] = s_sessions[i];
    }
    return n;
}

bool session_store_select(const char *id)
{
    int idx = find_session(id);
    if (idx < 0) {
        return false;
    }
    s_current = idx;
    return true;
}

const session_t *session_store_current(void)
{
    if (s_current < 0 || s_current >= s_session_count) {
        return NULL;
    }
    return &s_sessions[s_current];
}

int session_store_messages(const char *session_id, message_t *out, int max)
{
    if (session_id == NULL || out == NULL || max <= 0) {
        return 0;
    }
    int n = 0;
    for (int i = 0; i < s_message_count && n < max; i++) {
        if (strcmp(s_messages[i].session_id, session_id) == 0) {
            out[n++] = s_messages[i];
        }
    }
    return n;
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `make -C firmware-tab5/host_test test`

Expected: `all session_store tests passed`

- [ ] **Step 5: Commit only if the user asked**

```bash
git add firmware-tab5/main/session_types.h firmware-tab5/main/session_store.h firmware-tab5/main/session_store.c firmware-tab5/host_test
git commit -m "feat(tab5): add host-tested session store"
```

---

### Task 2: Mock source and live stub

**Files:**
- Create: `firmware-tab5/main/mock_session_source.h`
- Create: `firmware-tab5/main/mock_session_source.c`
- Create: `firmware-tab5/main/live_session_source.h`
- Create: `firmware-tab5/main/live_session_source.c`
- Modify: `firmware-tab5/host_test/test_session_store.c`
- Modify: `firmware-tab5/host_test/Makefile`

- [ ] **Step 1: Add failing tests for mock load and live stub**

Append to `firmware-tab5/host_test/test_session_store.c` before `main`:

```c
#include "../main/mock_session_source.h"
#include "../main/live_session_source.h"

static void test_mock_source_loads_sessions(void)
{
    session_store_reset();
    CHECK(mock_session_source_load() == true);
    session_t out[SESSION_MAX];
    int n = session_store_list(out, SESSION_MAX);
    CHECK(n >= 4 && n <= 6);
    CHECK(session_store_select(out[0].id) == true);
    message_t msgs[MESSAGE_MAX];
    CHECK(session_store_messages(out[0].id, msgs, MESSAGE_MAX) >= 1);
}

static void test_live_source_returns_empty(void)
{
    session_t sessions[SESSION_MAX];
    message_t messages[MESSAGE_MAX];
    CHECK(live_session_source_list(sessions, SESSION_MAX) == 0);
    CHECK(live_session_source_messages("s1", messages, MESSAGE_MAX) == 0);
}
```

Call both from `main` before the fail check.

Update Makefile `SRC`:

```make
SRC = test_session_store.c ../main/session_store.c ../main/mock_session_source.c ../main/live_session_source.c
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `make -C firmware-tab5/host_test test`

Expected: FAIL, mock/live headers missing.

- [ ] **Step 3: Implement mock and live sources**

Create `firmware-tab5/main/mock_session_source.h`:

```c
#pragma once

#include <stdbool.h>

bool mock_session_source_load(void);
```

Create `firmware-tab5/main/live_session_source.h`:

```c
#pragma once

#include "session_types.h"

int live_session_source_list(session_t *out, int max);
int live_session_source_messages(const char *session_id, message_t *out, int max);
```

Create `firmware-tab5/main/live_session_source.c`:

```c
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
```

Create `firmware-tab5/main/mock_session_source.c`:

```c
#include "mock_session_source.h"

#include <string.h>
#include "session_store.h"

static void add_session(const char *id, const char *title, session_status_t status, const char *preview)
{
    session_t s;
    memset(&s, 0, sizeof(s));
    strncpy(s.id, id, SESSION_ID_MAX - 1);
    strncpy(s.title, title, SESSION_TITLE_MAX - 1);
    strncpy(s.preview, preview, SESSION_PREVIEW_MAX - 1);
    s.status = status;
    s.updated_at = 1;
    session_store_add_session(&s);
}

static void add_message(const char *id, const char *session_id, message_role_t role, const char *text)
{
    message_t m;
    memset(&m, 0, sizeof(m));
    strncpy(m.id, id, SESSION_ID_MAX - 1);
    strncpy(m.session_id, session_id, SESSION_ID_MAX - 1);
    strncpy(m.text, text, MESSAGE_TEXT_MAX - 1);
    m.role = role;
    m.created_at = 1;
    session_store_add_message(&m);
}

bool mock_session_source_load(void)
{
    session_store_reset();

    add_session("tab5-ui", "Tab5 分栏 UI", SESSION_WORKING, "先把列表和对话做顺");
    add_message("m1", "tab5-ui", MSG_USER, "左边列表，右边对话，点一下就能切换。");
    add_message("m2", "tab5-ui", MSG_AGENT, "先用假数据把分栏和触控做顺。");
    add_message("m3", "tab5-ui", MSG_TOOL, "session_store.select(tab5-ui)");

    add_session("cursor-bridge", "Cursor Bridge", SESSION_COMPLETED, "hooks 已经能推状态");
    add_message("m4", "cursor-bridge", MSG_USER, "bridge 现在只盯 Cursor。");
    add_message("m5", "cursor-bridge", MSG_AGENT, "hooks 和 transcripts 都在跟。");

    add_session("pet-s3", "T-Display 宠物", SESSION_IDLE, "小屏继续当状态宠物");
    add_message("m6", "pet-s3", MSG_AGENT, "这块屏没有麦克风，语音放到 Tab5。");

    add_session("empty-preview", "空预览会话", SESSION_IDLE, "");
    add_message("m7", "empty-preview", MSG_USER, "这条会话没有预览。");

    add_session("voice-later", "语音以后再做", SESSION_IDLE, "输入暂未开放");
    add_message("m8", "voice-later", MSG_AGENT, "这一轮底部只放输入占位。");

    return session_store_select("tab5-ui");
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `make -C firmware-tab5/host_test test`

Expected: `all session_store tests passed`

- [ ] **Step 5: Commit only if the user asked**

```bash
git add firmware-tab5/main/mock_session_source.* firmware-tab5/main/live_session_source.* firmware-tab5/host_test
git commit -m "feat(tab5): add mock sessions and live source stub"
```

---

### Task 3: ESP-IDF project skeleton that compiles a blank screen path

**Files:**
- Create: `firmware-tab5/CMakeLists.txt`
- Create: `firmware-tab5/sdkconfig.defaults`
- Create: `firmware-tab5/main/CMakeLists.txt`
- Create: `firmware-tab5/main/idf_component.yml`
- Create: `firmware-tab5/main/app_main.c`
- Modify: `.gitignore`

- [ ] **Step 1: Create the ESP-IDF project files**

Create `firmware-tab5/CMakeLists.txt`:

```cmake
cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(tab5_conversation_ui)
```

Create `firmware-tab5/sdkconfig.defaults`:

```
CONFIG_IDF_TARGET="esp32p4"
CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y
CONFIG_SPIRAM=y
CONFIG_SPIRAM_SPEED_200M=y
CONFIG_PARTITION_TABLE_CUSTOM=n
```

Create `firmware-tab5/main/idf_component.yml`:

```yaml
dependencies:
  espressif/m5stack_tab5: "^1.3.0"
  lvgl/lvgl: "^9.2.0"
```

Create `firmware-tab5/main/CMakeLists.txt`:

```cmake
idf_component_register(
    SRCS
        "app_main.c"
        "session_store.c"
        "mock_session_source.c"
        "live_session_source.c"
    INCLUDE_DIRS "."
    REQUIRES m5stack_tab5 lvgl
)
```

Create `firmware-tab5/main/app_main.c`:

```c
#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "lvgl.h"
#include "mock_session_source.h"

static const char *TAG = "tab5_ui";

void app_main(void)
{
    mock_session_source_load();

    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }

    bsp_display_lock(0);
    bsp_display_rotate(disp, LV_DISPLAY_ROTATION_90);
    lv_obj_t *screen = lv_screen_active();
    lv_obj_set_style_bg_color(screen, lv_color_hex(0x101820), 0);
    lv_obj_t *label = lv_label_create(screen);
    lv_label_set_text(label, "AgentPet");
    lv_obj_center(label);
    bsp_display_unlock();

    bsp_display_brightness_set(80);
    ESP_LOGI(TAG, "Tab5 UI skeleton started");
}
```

Append to `.gitignore`:

```
# Tab5 ESP-IDF
firmware-tab5/build/
firmware-tab5/managed_components/
firmware-tab5/sdkconfig
firmware-tab5/sdkconfig.old
firmware-tab5/dependencies.lock
firmware-tab5/host_test/test_session_store
```

- [ ] **Step 2: Build with ESP-IDF 5.4.2**

Run:

```bash
. ~/esp/esp-idf/export.sh
cd firmware-tab5
idf.py set-target esp32p4
idf.py build
```

Expected: build succeeds and produces `firmware-tab5/build/tab5_conversation_ui.bin`.

If `CONFIG_SPIRAM_SPEED_200M` is rejected by this IDF/BSP combo, remove that one line and rebuild. Do not change `firmware/` or `bridge/`.

- [ ] **Step 3: Re-run host tests**

Run: `make -C firmware-tab5/host_test test`

Expected: PASS

- [ ] **Step 4: Commit only if the user asked**

```bash
git add firmware-tab5 .gitignore
git commit -m "feat(tab5): scaffold ESP-IDF project and display bring-up"
```

---

### Task 4: Theme, CJK font, and split shell

**Files:**
- Create: `firmware-tab5/main/theme.h`
- Create: `firmware-tab5/main/theme.c`
- Create: `firmware-tab5/main/ui_shell.h`
- Create: `firmware-tab5/main/ui_shell.c`
- Create: `firmware-tab5/main/font_cjk_16.c`
- Modify: `firmware-tab5/main/CMakeLists.txt`
- Modify: `firmware-tab5/main/app_main.c`

- [ ] **Step 1: Generate the CJK font**

`lv_font_conv` is already installed on this Mac. Use Hiragino Sans GB:

```bash
lv_font_conv --font "/System/Library/Fonts/Hiragino Sans GB.ttc" --size 16 --bpp 4 --format lvgl \
  --lv-include lvgl.h \
  --symbols " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_\`abcdefghijklmnopqrstuvwxyz{|}~本地样板暂无会话输入暂未开放显示初始化失败工作中完成空闲无标题空消息离线AgentPet电量时间()—" \
  -o firmware-tab5/main/font_cjk_16.c
```

If `lv_font_conv` is missing later, install it with `npm install -g lv_font_conv`.

Then edit the generated file so the font symbol is `font_cjk_16`. If the generator names it differently, rename the `lv_font_t` object to `font_cjk_16`.

- [ ] **Step 2: Add theme and shell**

Create `firmware-tab5/main/theme.h`:

```c
#pragma once

#include "lvgl.h"

#define UI_W 1280
#define UI_H 720
#define UI_TOP_H 56
#define UI_LIST_W 360

#define UI_COLOR_BG        0x101820
#define UI_COLOR_PANEL     0x182430
#define UI_COLOR_PANEL_ALT 0x223140
#define UI_COLOR_ACCENT    0x3DDC97
#define UI_COLOR_TEXT      0xE8EEF4
#define UI_COLOR_MUTED     0x93A4B5
#define UI_COLOR_USER      0x2B6CB0
#define UI_COLOR_AGENT     0x243140
#define UI_COLOR_TOOL      0x3A3320
#define UI_COLOR_WORKING   0xF6C945
#define UI_COLOR_DONE      0x3DDC97
#define UI_COLOR_IDLE      0x6B7C8D

extern const lv_font_t font_cjk_16;
```

Create `firmware-tab5/main/theme.c`:

```c
#include "theme.h"
```

Create `firmware-tab5/main/ui_shell.h`:

```c
#pragma once

#include "lvgl.h"

typedef struct {
    lv_obj_t *root;
    lv_obj_t *top_bar;
    lv_obj_t *status_label;
    lv_obj_t *battery_label;
    lv_obj_t *time_label;
    lv_obj_t *list_pane;
    lv_obj_t *chat_pane;
} ui_shell_t;

ui_shell_t *ui_shell_create(lv_obj_t *screen);
void ui_shell_set_status(ui_shell_t *shell, const char *status);
```

Create `firmware-tab5/main/ui_shell.c`:

```c
#include "ui_shell.h"

#include "theme.h"

static ui_shell_t s_shell;

static lv_obj_t *make_label(lv_obj_t *parent, const char *text, uint32_t color)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_style_text_font(label, &font_cjk_16, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(color), 0);
    return label;
}

ui_shell_t *ui_shell_create(lv_obj_t *screen)
{
    lv_obj_set_style_bg_color(screen, lv_color_hex(UI_COLOR_BG), 0);
    lv_obj_set_style_pad_all(screen, 0, 0);
    lv_obj_clear_flag(screen, LV_OBJ_FLAG_SCROLLABLE);

    s_shell.root = screen;

    s_shell.top_bar = lv_obj_create(screen);
    lv_obj_set_size(s_shell.top_bar, UI_W, UI_TOP_H);
    lv_obj_set_pos(s_shell.top_bar, 0, 0);
    lv_obj_set_style_bg_color(s_shell.top_bar, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_border_width(s_shell.top_bar, 0, 0);
    lv_obj_set_style_radius(s_shell.top_bar, 0, 0);
    lv_obj_set_style_pad_hor(s_shell.top_bar, 16, 0);
    lv_obj_clear_flag(s_shell.top_bar, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *title = make_label(s_shell.top_bar, "AgentPet", UI_COLOR_TEXT);
    lv_obj_align(title, LV_ALIGN_LEFT_MID, 0, 0);

    s_shell.time_label = make_label(s_shell.top_bar, "--", UI_COLOR_MUTED);
    lv_obj_align(s_shell.time_label, LV_ALIGN_RIGHT_MID, 0, 0);
    s_shell.battery_label = make_label(s_shell.top_bar, "--", UI_COLOR_MUTED);
    lv_obj_align(s_shell.battery_label, LV_ALIGN_RIGHT_MID, -72, 0);
    s_shell.status_label = make_label(s_shell.top_bar, "本地样板", UI_COLOR_ACCENT);
    lv_obj_align(s_shell.status_label, LV_ALIGN_RIGHT_MID, -140, 0);

    s_shell.list_pane = lv_obj_create(screen);
    lv_obj_set_size(s_shell.list_pane, UI_LIST_W, UI_H - UI_TOP_H);
    lv_obj_set_pos(s_shell.list_pane, 0, UI_TOP_H);
    lv_obj_set_style_bg_color(s_shell.list_pane, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_border_width(s_shell.list_pane, 0, 0);
    lv_obj_set_style_radius(s_shell.list_pane, 0, 0);
    lv_obj_set_style_pad_all(s_shell.list_pane, 8, 0);

    s_shell.chat_pane = lv_obj_create(screen);
    lv_obj_set_size(s_shell.chat_pane, UI_W - UI_LIST_W, UI_H - UI_TOP_H);
    lv_obj_set_pos(s_shell.chat_pane, UI_LIST_W, UI_TOP_H);
    lv_obj_set_style_bg_color(s_shell.chat_pane, lv_color_hex(UI_COLOR_BG), 0);
    lv_obj_set_style_border_width(s_shell.chat_pane, 0, 0);
    lv_obj_set_style_radius(s_shell.chat_pane, 0, 0);
    lv_obj_set_style_pad_all(s_shell.chat_pane, 12, 0);

    return &s_shell;
}

void ui_shell_set_status(ui_shell_t *shell, const char *status)
{
    if (shell == NULL || shell->status_label == NULL) {
        return;
    }
    lv_label_set_text(shell->status_label, status ? status : "--");
}
```

Update `firmware-tab5/main/CMakeLists.txt` `SRCS` to include `theme.c`, `ui_shell.c`, `font_cjk_16.c`.

Replace the label-only part of `app_main.c` UI creation with:

```c
    bsp_display_lock(0);
    bsp_display_rotate(disp, LV_DISPLAY_ROTATION_90);
    ui_shell_create(lv_screen_active());
    bsp_display_unlock();
```

Add `#include "ui_shell.h"`.

This round battery and time stay `--` because INA226/RTC are not wired yet.

- [ ] **Step 3: Build**

Run:

```bash
. ~/esp/esp-idf/export.sh
cd firmware-tab5
idf.py build
```

Expected: build succeeds.

- [ ] **Step 4: Commit only if the user asked**

```bash
git add firmware-tab5/main
git commit -m "feat(tab5): add landscape shell and CJK theme"
```

---

### Task 5: Session list view

**Files:**
- Create: `firmware-tab5/main/session_list.h`
- Create: `firmware-tab5/main/session_list.c`
- Modify: `firmware-tab5/main/CMakeLists.txt`
- Modify: `firmware-tab5/main/app_main.c`

- [ ] **Step 1: Implement the list view**

Create `firmware-tab5/main/session_list.h`:

```c
#pragma once

#include "lvgl.h"

typedef void (*session_list_select_cb_t)(const char *session_id);

lv_obj_t *session_list_create(lv_obj_t *parent, session_list_select_cb_t on_select);
void session_list_refresh(lv_obj_t *list);
```

Create `firmware-tab5/main/session_list.c`:

```c
#include "session_list.h"

#include <stdio.h>
#include <string.h>
#include "session_store.h"
#include "theme.h"

static session_list_select_cb_t s_on_select = NULL;
static char s_row_ids[SESSION_MAX][SESSION_ID_MAX];

static uint32_t status_color(session_status_t status)
{
    if (status == SESSION_WORKING) {
        return UI_COLOR_WORKING;
    }
    if (status == SESSION_COMPLETED) {
        return UI_COLOR_DONE;
    }
    return UI_COLOR_IDLE;
}

static void on_row_clicked(lv_event_t *e)
{
    const char *id = (const char *)lv_event_get_user_data(e);
    if (id == NULL || s_on_select == NULL) {
        return;
    }
    s_on_select(id);
}

lv_obj_t *session_list_create(lv_obj_t *parent, session_list_select_cb_t on_select)
{
    s_on_select = on_select;
    lv_obj_t *list = lv_obj_create(parent);
    lv_obj_set_size(list, LV_PCT(100), LV_PCT(100));
    lv_obj_set_style_bg_opa(list, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(list, 0, 0);
    lv_obj_set_style_pad_all(list, 0, 0);
    lv_obj_set_flex_flow(list, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(list, 8, 0);
    lv_obj_set_scroll_dir(list, LV_DIR_VER);
    session_list_refresh(list);
    return list;
}

void session_list_refresh(lv_obj_t *list)
{
    if (list == NULL) {
        return;
    }
    lv_obj_clean(list);

    session_t sessions[SESSION_MAX];
    int n = session_store_list(sessions, SESSION_MAX);
    if (n == 0) {
        lv_obj_t *empty = lv_label_create(list);
        lv_label_set_text(empty, "暂无会话");
        lv_obj_set_style_text_font(empty, &font_cjk_16, 0);
        lv_obj_set_style_text_color(empty, lv_color_hex(UI_COLOR_MUTED), 0);
        return;
    }

    const session_t *current = session_store_current();
    for (int i = 0; i < n; i++) {
        lv_obj_t *row = lv_button_create(list);
        lv_obj_set_width(row, LV_PCT(100));
        lv_obj_set_height(row, sessions[i].preview[0] ? 72 : 56);
        bool selected = current && strcmp(current->id, sessions[i].id) == 0;
        lv_obj_set_style_bg_color(row, lv_color_hex(selected ? UI_COLOR_PANEL_ALT : UI_COLOR_PANEL), 0);
        lv_obj_set_style_bg_color(row, lv_color_hex(UI_COLOR_PANEL_ALT), LV_STATE_PRESSED);
        lv_obj_set_style_radius(row, 10, 0);
        lv_obj_set_style_border_width(row, selected ? 2 : 0, 0);
        lv_obj_set_style_border_color(row, lv_color_hex(UI_COLOR_ACCENT), 0);

        lv_obj_t *dot = lv_obj_create(row);
        lv_obj_set_size(dot, 10, 10);
        lv_obj_align(dot, LV_ALIGN_LEFT_MID, 8, 0);
        lv_obj_set_style_radius(dot, LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(dot, lv_color_hex(status_color(sessions[i].status)), 0);
        lv_obj_set_style_border_width(dot, 0, 0);
        lv_obj_clear_flag(dot, LV_OBJ_FLAG_CLICKABLE);

        lv_obj_t *title = lv_label_create(row);
        lv_label_set_text(title, sessions[i].title);
        lv_label_set_long_mode(title, LV_LABEL_LONG_DOT);
        lv_obj_set_width(title, UI_LIST_W - 64);
        lv_obj_set_style_text_font(title, &font_cjk_16, 0);
        lv_obj_set_style_text_color(title, lv_color_hex(UI_COLOR_TEXT), 0);
        lv_obj_align(title, LV_ALIGN_TOP_LEFT, 28, 8);

        if (sessions[i].preview[0] != '\0') {
            lv_obj_t *preview = lv_label_create(row);
            lv_label_set_text(preview, sessions[i].preview);
            lv_label_set_long_mode(preview, LV_LABEL_LONG_DOT);
            lv_obj_set_width(preview, UI_LIST_W - 64);
            lv_obj_set_style_text_font(preview, &font_cjk_16, 0);
            lv_obj_set_style_text_color(preview, lv_color_hex(UI_COLOR_MUTED), 0);
            lv_obj_align(preview, LV_ALIGN_BOTTOM_LEFT, 28, -8);
        }

        strncpy(s_row_ids[i], sessions[i].id, SESSION_ID_MAX - 1);
        s_row_ids[i][SESSION_ID_MAX - 1] = '\0';
        lv_obj_add_event_cb(row, on_row_clicked, LV_EVENT_CLICKED, s_row_ids[i]);
    }
}
```

The row `user_data` pointer must remain valid after refresh. Store session ids in a static array in `session_list.c`:

```c
static char s_row_ids[SESSION_MAX][SESSION_ID_MAX];
```

In the loop, copy `sessions[i].id` into `s_row_ids[i]` and pass `s_row_ids[i]` to the event callback. Replace the earlier `sessions[i].id` user-data argument with `s_row_ids[i]`.

Update CMake `SRCS` with `session_list.c`.

- [ ] **Step 2: Wire list into app_main for a first visual**

Replace the UI section of `firmware-tab5/main/app_main.c` with:

```c
#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "lvgl.h"
#include "mock_session_source.h"
#include "session_list.h"
#include "session_store.h"
#include "ui_shell.h"

static const char *TAG = "tab5_ui";
static lv_obj_t *s_list = NULL;

static void on_session_selected(const char *session_id)
{
    if (!session_store_select(session_id)) {
        return;
    }
    session_list_refresh(s_list);
}

void app_main(void)
{
    mock_session_source_load();

    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }

    bsp_display_lock(0);
    bsp_display_rotate(disp, LV_DISPLAY_ROTATION_90);
    ui_shell_t *shell = ui_shell_create(lv_screen_active());
    s_list = session_list_create(shell->list_pane, on_session_selected);
    bsp_display_unlock();

    bsp_display_brightness_set(80);
    ESP_LOGI(TAG, "Tab5 UI list started");
}
```

- [ ] **Step 3: Build**

Run: `idf.py build` in `firmware-tab5` after exporting IDF 5.4.2.

Expected: build succeeds.

- [ ] **Step 4: Commit only if the user asked**

```bash
git add firmware-tab5/main
git commit -m "feat(tab5): add tappable session list"
```

---

### Task 6: Conversation view and session switching

**Files:**
- Create: `firmware-tab5/main/conversation_view.h`
- Create: `firmware-tab5/main/conversation_view.c`
- Modify: `firmware-tab5/main/CMakeLists.txt`
- Modify: `firmware-tab5/main/app_main.c`
- Modify: `firmware-tab5/main/session_list.c` if the select callback needs the conversation view

- [ ] **Step 1: Implement conversation view**

Create `firmware-tab5/main/conversation_view.h`:

```c
#pragma once

#include "lvgl.h"

lv_obj_t *conversation_view_create(lv_obj_t *parent);
void conversation_view_refresh(lv_obj_t *view);
```

Create `firmware-tab5/main/conversation_view.c`:

```c
#include "conversation_view.h"

#include "session_store.h"
#include "theme.h"

static lv_obj_t *s_header = NULL;
static lv_obj_t *s_messages = NULL;

static const char *status_text(session_status_t status)
{
    if (status == SESSION_WORKING) {
        return "工作中";
    }
    if (status == SESSION_COMPLETED) {
        return "完成";
    }
    return "空闲";
}

static void fade_in(lv_obj_t *obj)
{
    lv_obj_set_style_opa(obj, LV_OPA_40, 0);
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, obj);
    lv_anim_set_values(&a, LV_OPA_40, LV_OPA_COVER);
    lv_anim_set_time(&a, 120);
    lv_anim_set_exec_cb(&a, (lv_anim_exec_xcb_t)lv_obj_set_style_opa);
    lv_anim_start(&a);
}

lv_obj_t *conversation_view_create(lv_obj_t *parent)
{
    lv_obj_t *root = lv_obj_create(parent);
    lv_obj_set_size(root, LV_PCT(100), LV_PCT(100));
    lv_obj_set_style_bg_opa(root, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(root, 0, 0);
    lv_obj_set_style_pad_all(root, 0, 0);
    lv_obj_set_flex_flow(root, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(root, 8, 0);
    lv_obj_clear_flag(root, LV_OBJ_FLAG_SCROLLABLE);

    s_header = lv_label_create(root);
    lv_obj_set_style_text_font(s_header, &font_cjk_16, 0);
    lv_obj_set_style_text_color(s_header, lv_color_hex(UI_COLOR_TEXT), 0);

    s_messages = lv_obj_create(root);
    lv_obj_set_width(s_messages, LV_PCT(100));
    lv_obj_set_flex_grow(s_messages, 1);
    lv_obj_set_style_bg_opa(s_messages, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(s_messages, 0, 0);
    lv_obj_set_style_pad_all(s_messages, 0, 0);
    lv_obj_set_flex_flow(s_messages, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(s_messages, 8, 0);
    lv_obj_set_scroll_dir(s_messages, LV_DIR_VER);

    lv_obj_t *input = lv_obj_create(root);
    lv_obj_set_size(input, LV_PCT(100), 48);
    lv_obj_set_style_bg_color(input, lv_color_hex(UI_COLOR_PANEL), 0);
    lv_obj_set_style_radius(input, 10, 0);
    lv_obj_set_style_border_width(input, 0, 0);
    lv_obj_clear_flag(input, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_t *hint = lv_label_create(input);
    lv_label_set_text(hint, "输入暂未开放");
    lv_obj_set_style_text_font(hint, &font_cjk_16, 0);
    lv_obj_set_style_text_color(hint, lv_color_hex(UI_COLOR_MUTED), 0);
    lv_obj_align(hint, LV_ALIGN_LEFT_MID, 12, 0);

    conversation_view_refresh(root);
    return root;
}

void conversation_view_refresh(lv_obj_t *view)
{
    (void)view;
    if (s_header == NULL || s_messages == NULL) {
        return;
    }

    lv_obj_clean(s_messages);
    const session_t *current = session_store_current();
    if (current == NULL) {
        lv_label_set_text(s_header, "暂无会话");
        return;
    }

    lv_label_set_text_fmt(s_header, "%s  ·  %s", current->title, status_text(current->status));

    message_t msgs[MESSAGE_MAX];
    int n = session_store_messages(current->id, msgs, MESSAGE_MAX);
    int bubble_w = ((UI_W - UI_LIST_W - 48) * 70) / 100;
    for (int i = 0; i < n; i++) {
        lv_obj_t *row = lv_obj_create(s_messages);
        lv_obj_set_width(row, LV_PCT(100));
        lv_obj_set_height(row, LV_SIZE_CONTENT);
        lv_obj_set_style_bg_opa(row, LV_OPA_TRANSP, 0);
        lv_obj_set_style_border_width(row, 0, 0);
        lv_obj_set_style_pad_all(row, 0, 0);
        lv_obj_clear_flag(row, LV_OBJ_FLAG_SCROLLABLE);

        lv_obj_t *bubble = lv_obj_create(row);
        lv_obj_set_width(bubble, bubble_w);
        lv_obj_set_height(bubble, LV_SIZE_CONTENT);
        lv_obj_set_style_radius(bubble, 12, 0);
        lv_obj_set_style_border_width(bubble, 0, 0);
        lv_obj_set_style_pad_all(bubble, 10, 0);
        uint32_t bg = UI_COLOR_AGENT;
        if (msgs[i].role == MSG_USER) {
            bg = UI_COLOR_USER;
            lv_obj_align(bubble, LV_ALIGN_RIGHT_MID, 0, 0);
        } else {
            if (msgs[i].role == MSG_TOOL) {
                bg = UI_COLOR_TOOL;
            }
            lv_obj_align(bubble, LV_ALIGN_LEFT_MID, 0, 0);
        }
        lv_obj_set_style_bg_color(bubble, lv_color_hex(bg), 0);

        lv_obj_t *text = lv_label_create(bubble);
        lv_label_set_text(text, msgs[i].text);
        lv_label_set_long_mode(text, LV_LABEL_LONG_WRAP);
        lv_obj_set_width(text, bubble_w - 20);
        lv_obj_set_style_text_font(text, &font_cjk_16, 0);
        lv_obj_set_style_text_color(text, lv_color_hex(UI_COLOR_TEXT), 0);
    }

    lv_obj_update_layout(s_messages);
    uint32_t count = lv_obj_get_child_count(s_messages);
    if (count > 0) {
        lv_obj_scroll_to_view(lv_obj_get_child(s_messages, count - 1), LV_ANIM_OFF);
    }
    fade_in(s_messages);
}
```

Update CMake `SRCS` with `conversation_view.c`.

The `lv_obj_set_style_opa` animation exec callback signature must match the LVGL 9 version pulled by the BSP. If the build fails on that cast, wrap it:

```c
static void set_opa(void *obj, int32_t v)
{
    lv_obj_set_style_opa((lv_obj_t *)obj, (lv_opa_t)v, 0);
}
```

and pass `set_opa` to `lv_anim_set_exec_cb`.

- [ ] **Step 2: Switch sessions from the list**

Replace `firmware-tab5/main/app_main.c` with:

```c
#include "bsp/esp-bsp.h"
#include "esp_log.h"
#include "lvgl.h"
#include "conversation_view.h"
#include "mock_session_source.h"
#include "session_list.h"
#include "session_store.h"
#include "ui_shell.h"

static const char *TAG = "tab5_ui";
static lv_obj_t *s_list = NULL;
static lv_obj_t *s_chat = NULL;

static void on_session_selected(const char *session_id)
{
    if (!session_store_select(session_id)) {
        return;
    }
    session_list_refresh(s_list);
    conversation_view_refresh(s_chat);
}

void app_main(void)
{
    mock_session_source_load();

    lv_display_t *disp = bsp_display_start();
    if (disp == NULL) {
        ESP_LOGE(TAG, "display init failed");
        return;
    }

    bsp_display_lock(0);
    bsp_display_rotate(disp, LV_DISPLAY_ROTATION_90);
    ui_shell_t *shell = ui_shell_create(lv_screen_active());
    s_list = session_list_create(shell->list_pane, on_session_selected);
    s_chat = conversation_view_create(shell->chat_pane);
    bsp_display_unlock();

    bsp_display_brightness_set(80);
    ESP_LOGI(TAG, "Tab5 conversation UI started");
}
```

- [ ] **Step 3: Build and re-run host tests**

```bash
make -C firmware-tab5/host_test test
. ~/esp/esp-idf/export.sh
cd firmware-tab5 && idf.py build
```

Expected: host tests pass and firmware builds.

- [ ] **Step 4: Commit only if the user asked**

```bash
git add firmware-tab5/main
git commit -m "feat(tab5): add conversation pane and session switching"
```

---

### Task 7: Error paths, README, and no-touch check

**Files:**
- Modify: `firmware-tab5/main/app_main.c`
- Create: `firmware-tab5/README.md`

- [ ] **Step 1: Handle display init failure**

Keep the existing NULL check in `app_main.c`. After `bsp_display_start()` succeeds, if `ui_shell_create`, `session_list_create`, or `conversation_view_create` returns NULL, replace the screen contents with:

```c
lv_obj_t *screen = lv_screen_active();
lv_obj_clean(screen);
lv_obj_t *err = lv_label_create(screen);
lv_label_set_text(err, "显示初始化失败");
lv_obj_set_style_text_font(err, &font_cjk_16, 0);
lv_obj_center(err);
```

Include `theme.h` in `app_main.c` for `font_cjk_16`.

- [ ] **Step 2: Write README**

Create `firmware-tab5/README.md`:

```markdown
# Tab5 conversation UI

Landscape split-pane prototype for M5Stack Tab5. Left: session list. Right: current conversation. This round uses mock sessions only.

## Host tests

```bash
make -C firmware-tab5/host_test test
```

## Build

```bash
. ~/esp/esp-idf/export.sh
cd firmware-tab5
idf.py set-target esp32p4
idf.py build
```

ESP-IDF 5.4.2 is required.

## Flash later

This overwrites the factory demo.

```bash
idf.py -p PORT flash monitor
```

Restore factory firmware with M5Burner and the Tab5 factory image.
```

- [ ] **Step 3: Verify untouched S3/bridge paths**

Run:

```bash
git diff -- firmware bridge tests
make -C firmware-tab5/host_test test
. ~/esp/esp-idf/export.sh
cd firmware-tab5 && idf.py build
```

Expected:

- `git diff -- firmware bridge tests` prints nothing
- host tests pass
- Tab5 firmware builds

- [ ] **Step 4: Commit only if the user asked**

```bash
git add firmware-tab5
git commit -m "docs(tab5): add build notes and display failure path"
```

---

## Spec coverage

| Spec item | Task |
|---|---|
| New `firmware-tab5/` ESP-IDF + BSP + LVGL | 3, 4 |
| Landscape 1280×720 split view | 4, 5, 6 |
| Session list + conversation + switch | 5, 6 |
| Mock data, live stub | 2 |
| Empty / missing-field handling | 1 |
| Host tests | 1, 2 |
| Firmware builds without board | 3, 6, 7 |
| S3 firmware and bridge untouched | 7 |
| Hardware flash checks | Deferred until board is connected |
| Voice, camera, live Cursor, Launcher | Out of scope |

## Hardware follow-up (not this plan)

When the Tab5 is plugged in: flash, confirm landscape, tap/scroll, session switch, no full-screen flash. If rotation 90 is mirrored, rebuild once with `LV_DISPLAY_ROTATION_270`.
