# Tab5 会话分栏 UI 样板 —— 设计文档

日期：2026-12-19  
状态：已批准  
仓库：`/Users/yanx/ESP32/CodexPet`  
目标板：M5Stack Tab5（SKU C145/K145），出厂固件状态，当前未连接电脑

## 1. 目标

在 Tab5 的 5 寸 1280×720 触屏上，先做一套可切换会话的分栏 UI 样板。这一轮把触控、滚动、选中和切会话做顺，数据先用本地假会话；接口按真实 Cursor 会话预留，板子连上后再接现有 bridge。

第一版范围：

- 横屏同时显示会话列表和当前对话
- 点击列表切换对话
- 本地假数据驱动界面
- 会话数据接口按真实 Cursor 会话建模
- 本机可编译出 Tab5 固件

这一轮不做：

- 语音输入、发送消息
- 摄像头
- 真正连接 Mac / Cursor
- M5Launcher 多固件安装
- 改动现有 T-Display-S3 固件和 Cursor bridge

## 2. 架构

选用 ESP-IDF + 官方 Tab5 BSP + LVGL。理由：Tab5 面板是 MIPI 720p，横屏需要旋转；Arduino + M5GFX 能跑，但列表滚动和切页更容易掉帧。ESP-IDF BSP 能走帧缓冲、防撕裂和 P4 硬件加速，更适合分栏 UI。

```text
firmware-tab5/                 新 ESP-IDF 工程，独立于 firmware/
        │
        ├─ BSP / LVGL          显示、触控、横屏
        ├─ UiShell             顶栏 + 左右分栏
        ├─ SessionList         左侧会话列表
        ├─ ConversationView    右侧消息流
        └─ SessionStore
                ├─ MockSessionSource   本轮启用
                └─ LiveSessionSource   本轮空壳
```

与现有工程的关系：

| 项 | 现状 | 本轮 |
|---|---|---|
| T-Display-S3 固件 | `firmware/` Arduino / PlatformIO | 不改 |
| Cursor bridge | `bridge/` | 不改 |
| Tab5 固件 | 无 | 新建 `firmware-tab5/` |
| 数据 | Cursor hooks + transcripts | 仅假数据，接口预留 |

技术约束：

- ESP-IDF 5.4.x，优先 5.4.2，目标芯片 `esp32p4`
- 组件：`espressif/m5stack_tab5`
- UI：LVGL，经 BSP 的 display/touch 接口
- 逻辑分辨率：横屏 1280×720
- Flash 16MB，PSRAM 32MB
- 现有 `feature/tdisplay-s3` 分支上开发，不把 Tab5 代码塞进 S3 PlatformIO 环境

## 3. 界面

横屏 1280×720。

### 3.1 顶栏

高度约 56px。

- 左：产品名 `AgentPet`
- 右：连接状态、电量、时间
- 本轮连接状态固定显示 `本地样板`
- 电量和时间能读到就显示，读不到显示 `--`

### 3.2 左侧会话列表

宽度约 360px。

每一项显示：

- 标题
- 最后一句预览，单行截断
- 状态点：工作中 / 完成 / 空闲

交互：

- 当前会话高亮
- 列表可上下滑
- 点一项立刻切换右侧对话
- 第一版提供 4～6 条假会话

### 3.3 右侧对话区

- 顶部：当前会话标题 + 状态
- 中间：可滚动消息流
  - 用户消息靠右
  - Agent 消息靠左
  - 工具消息靠左，显示简短摘要
- 底部：输入条占位，文案 `输入暂未开放`，不可发送
- 切会话时右侧换成该会话消息，并滚到最新一条

### 3.4 交互

- 点选、滑动都走触控
- 切换会话使用短过渡，避免整屏闪白
- 选中态、按压态必须可见
- 列表和对话各自独立滚动，互不抢手势

## 4. 数据与组件

界面只依赖 `SessionStore`，不关心数据来自假数据还是以后的 bridge。

### 4.1 数据模型

`Session`：

- `id`：稳定字符串
- `title`
- `status`：`working` / `completed` / `idle`
- `updated_at`：Unix 秒，未知则为 0
- `preview`：最后一句，可空；空则列表不显示预览行

`Message`：

- `id`
- `session_id`
- `role`：`user` / `agent` / `tool`
- `text`
- `created_at`：Unix 秒，未知则为 0

### 4.2 组件

- `SessionStore`：`list()`、`select(id)`、`current()`、`messages(id)`
- `MockSessionSource`：开机灌入假会话
- `LiveSessionSource`：空壳，本轮不调用；若被调用则返回空列表，不接入网络
- `UiShell`：顶栏 + 分栏
- `SessionList`：列表渲染、点选、滚动
- `ConversationView`：消息流、空状态、输入占位
- `Theme`：颜色、间距、字体

### 4.3 数据流

1. 开机由 `MockSessionSource` 填充 `SessionStore`
2. 默认选中第一条会话
3. 点列表调用 `select(id)`，右侧重绘该会话
4. 以后真实数据只替换 Source，界面不改

## 5. 出错处理

- 没有会话：左侧 `暂无会话`，右侧空状态，不黑屏、不重启
- 点到不存在的会话：忽略，保持当前对话
- 消息缺字段：用占位文案，跳过坏数据，其余照常显示
- 显示或触控初始化失败：串口打日志；若屏还能用，显示 `显示初始化失败`
- 以后真实数据失败：顶栏标 `离线`，保留最后一次成功数据，不清空界面

## 6. 验收

本轮必须完成：

- 本机编出 Tab5 固件
- 代码结构符合第 4 节，假数据能驱动列表和对话
- 空列表、缺字段路径有主机侧单元测试或等价的可运行检查
- 现有 T-Display-S3 工程和 bridge 无改动

板子连上后补做，不作为本轮必须完成：

- 刷机后横屏方向正确
- 触控点选和滑动跟手
- 点列表能切换对话
- 列表和对话能独立滑动
- 切会话没有明显闪白或卡死

## 7. 恢复出厂

本轮固件会覆盖出厂 Demo。需要恢复时，用 M5Burner 烧回 Tab5 出厂固件。
