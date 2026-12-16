# AgentPet（Cursor 版）—— 设计文档

日期：2026-12-16  
状态：已批准  
分支：`feature/agentpet-cursor`（从 `feature/tdisplay-s3` 拉出）

## 1. 目标

把现有 CodexPet 做成**独立的 Cursor Agent 版桌面宠物**：Mac 上监听 Cursor Agent/Chat → Bridge → BLE → ESP32。  
不依赖 Codex / DSH 路径；产品名改为中性的 **AgentPet**。

第一版范围：

- 只盯 **Agent / Chat**（不含 Composer、Cloud Agent）
- **Hooks + transcripts 双通道**
- 固件轻量改名，**BLE UUID / 状态机 / 动画不动**
- 用量：能读到 Cursor 本地信号就推，否则显示 `--`

## 2. 架构

```text
Cursor Agent (Chat)
        │
        ├─ Hooks ──HTTP──► AgentPet Bridge (Mac)
        │                      │
        └─ agent-transcripts ──┘
                               │ BLE（现有协议）
                               ▼
                         ESP32 AgentPet
                      (状态 / 动画 / 任务行)
```

与现状的差异：

| 项 | CodexPet（现状） | AgentPet Cursor 版 |
|---|---|---|
| 监控源 | Codex hooks/JSONL + DSH | Cursor hooks + transcripts |
| 产品名 / BLE 名 | CodexPet | AgentPet |
| DeepSeek 余额 | 有 | 去掉；改为尽力显示 Cursor 用量 |
| 固件协议 | 现有 | 复用（UUID 不变） |

## 3. 组件

### 3.1 Bridge

| 文件 | 职责 |
|---|---|
| `bridge/cursor_monitor.py` | **新增**：hooks 入站回调 + 轮询 transcripts，映射宠物状态 |
| `bridge/main.py` | StateHub 只聚合 Cursor；去掉 Codex/DSH/DeepSeek balance 专用逻辑 |
| `bridge/config.yaml` | `monitor` 改为 Cursor 路径与 hook 端口；去掉 `dsh` / `deepseek` 必填段 |
| `bridge/ble_server.py` | 基本不动；设备扫描名改为 AgentPet |
| `bridge/hook_server.py` | 复用：本地 HTTP 收 hook 事件 |
| `bridge/codex_monitor.py` / `dsh_monitor.py` / DeepSeek 相关 usage | 文件可留在树里，但 `main.py` 不再 import/启动；本分支运行时零依赖 |

用户级 hooks（本机一次配置）：

- `~/.cursor/hooks.json` + 小脚本：把选定事件 POST 到 `http://127.0.0.1:<hook_port>/`
- 事件至少包括：`sessionStart`、`beforeSubmitPrompt`、`preToolUse`、`postToolUse`、`postToolUseFailure`、`stop`（以及文档确认可用的权限等待类事件，若有则映射 WAITING）

### 3.2 Transcripts 轮询

扫描根（可配置，默认两处都扫）：

- `~/.cursor/projects/**/agent-transcripts/**/*.jsonl`
- `~/.grok/agent-host-daemon/projects/**/agent-transcripts/**/*.jsonl`

策略（对齐现有 Codex/DSH monitor）：

- 按 mtime / 文件增长增量读
- 解析新增 JSONL 行；未知类型忽略
- 有用户提示或 agent/tool 活动 → WORKING；会话明显结束 → COMPLETED
- 任务文本 = 最近一条用户提示摘要（截断到 BLE 可承载长度）

### 3.3 固件（轻改）

改字符串 / 展示，不改协议：

- `BLE_DEVICE_NAME` → `AgentPet`
- 启动标题、串口 banner、Wi‑Fi AP SSID / 配网页标题 → AgentPet
- 原「DeepSeek 余额」行改为中性「用量」标签
- PetState、动画、BLE service/characteristic UUID **保持不变**（避免重配对与协议分裂）

## 4. 状态映射

| 来源 | → 宠物状态 |
|---|---|
| `sessionStart` / 无明显活动 | IDLE |
| `beforeSubmitPrompt` / `preToolUse` / `postToolUse` / transcript 有新 agent 或 tool 活动 | WORKING |
| hooks 能区分的权限/等待事件（若平台提供） | WAITING |
| `stop` / 会话结束信号 | COMPLETED → 短时保持后 IDLE |
| `postToolUseFailure` / 明显错误 | ERROR |
| 两通道均长时间无活动 | SLEEP |

合并规则（StateHub）：

- 最近活动优先
- COMPLETED 保持可见一段时间（沿用现有 ~10s 量级）后再落到 IDLE
- 空闲超时 → SLEEP（配置项保留）

Agent 列表（AGENTS 行，格式兼容现有固件解析）：

- id 形如 `cursor-<短id>`，展示名优先用工作区文件夹名
- busy（WORKING / WAITING）排前

## 5. 用量

- 实现前探测本地可读信号（例如 `~/.cursor/ai-tracking/`、Cursor Application Support 缓存等）
- 有稳定、非敏感字段则经现有 BLE usage/balance 通道推送（语义改为「用量」）
- 读不到或格式不稳：显示 `--`，不阻塞主状态链路
- **不做**需要登录墙、付费墙或抓取远程账单页的方案

## 6. 错误处理

- hooks 未安装 / 端口不通：仅靠 transcripts，bridge 继续跑
- transcript 半行 JSON / 损坏：跳过该行或该文件，记 warning
- 会话文件轮换或删除：重置 offset
- BLE 断线：bridge 按现有策略重连；设备保留最后本地状态
- 未知 hook / transcript 事件：忽略

## 7. 非目标（第一版不做）

- Composer、Tab、Cloud/后台 Agent 监控
- 养成系统、音效、震动等新互动
- 更换 BLE UUID 或重做动画资源
- 在同一运行配置里继续挂 Codex/DSH
- 远程 Cursor 账单/配额 API（除非日后有官方稳定本地接口）

## 8. 验收

- [ ] Cursor Agent 开聊 → 宠物 WORKING
- [ ] 停下来 → COMPLETED → IDLE
- [ ] 长时间无活动 → SLEEP
- [ ] 任务行显示最近用户提示摘要
- [ ] 多会话时 AGENTS 列表正确且 busy 优先
- [ ] 不装 hooks 时，仅 transcripts 仍能驱动状态
- [ ] 用量有则显示，无则 `--`
- [ ] 设备广播名 / UI 文案为 AgentPet；与旧 CodexPet bridge 不混用同一配置

## 9. 实施顺序（概要）

1. 拉分支 `feature/agentpet-cursor`
2. 落地 `cursor_monitor` + 配置 + hooks 安装说明/脚本
3. 改 `main.py` 主路径为 Cursor-only
4. 固件轻量改名与「用量」标签
5. 用量探测（有则接，无则 `--`）
6. 按验收清单用真实 Cursor Agent 会话验证
