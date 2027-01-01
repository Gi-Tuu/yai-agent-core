# YAI Agent Core

[English](README.en.md) · **简体中文** · [文档站](https://gi-tuu.github.io/yai-agent-core/) · [English docs](https://gi-tuu.github.io/yai-agent-core/index.en/)

[![CI](https://github.com/Gi-Tuu/yai-agent-core/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Gi-Tuu/yai-agent-core/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/Gi-Tuu/yai-agent-core/badge)](https://scorecard.dev/viewer/?uri=github.com/Gi-Tuu/yai-agent-core)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15360/badge)](https://www.bestpractices.dev/projects/15360)
[![AgentRank](https://agentrank-ai.com/api/v1/badge/Gi-Tuu--yai-agent-core)](https://agentrank-ai.com/tool/Gi-Tuu--yai-agent-core/?utm_source=badge&utm_medium=readme&utm_campaign=agentrank_badge)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Version](https://img.shields.io/badge/version-v1.0.0-blue.svg)](CHANGELOG.md)
[![Kernel](https://img.shields.io/badge/kernel-0%20third%20party%20deps-c0392b)](pyproject.toml)

<p align="center"><b>给每个软件，一颗会思考的心脏。</b></p>

> 进程内嵌入式、**自适应**的 Agent 内核 —— **Agent 世界的 SQLite**。
> 不必部署一个智能体平台，也不必写 Agent Loop / Planner / 工具选择代码：把内核 `import`
> 进你**已有的软件**，宿主只声明“我有什么能力”，Core 自动发现能力、选策略、调工具、完成任务。

<p align="center">
  <img src="docs/assets/desktop-panel.png" alt="YAI 灵动岛员工面板：对话为主体，思考链与调用链折叠成过程步，含税任务从发现工具到归档完整闭环" width="520">
</p>

<p align="center"><b>一个浮窗，就是一个数字员工。</b> 对话为主体，思考链与工具调用折叠成“TRACE // 推理过程 N 步”；
路由、能力缺口、新工具飞入、授权卡全部由真实内核事件驱动。截图数据均为虚构。</p>

<p align="center">
  <img src="docs/assets/demo.gif" alt="27 秒演示：CopilotKit 聊天 → AG-UI 事件 → Box 云桌面" width="760">
</p>

<p align="center"><b>27 秒看完整链路</b>：CopilotKit 聊天 → AG-UI 事件（含 TOOL_CALL_*）→ Box 云桌面通过 MCP 驱动。</p>

## 30 秒跑起来

只装库、零 Key、离线可跑 —— 内核本体零第三方硬依赖：

```bash
pip install yai-agent-core
```

```python
import asyncio
from yai_core import AgentCore, ScriptedModel, ModelResponse, ToolCallRequest, build_spec

def search_notes(keyword: str) -> list[str]:
    """搜索宿主笔记库。"""            # 你自己的普通业务函数，没有任何 Agent 代码
    return {"周报": ["Core 骨架", "工具调用"]}.get(keyword, [])

# 离线确定性模型（真实上线整体换成 OpenAICompatProvider）：先调工具，再给结论
model = ScriptedModel([
    ModelResponse(content="", tool_calls=[ToolCallRequest(id="c1", name="search_notes",
                 arguments={"keyword": "周报"})]),
    ModelResponse(content="本周周报 2 条。"),
])
core = AgentCore(model)
core.register_tools([build_spec(search_notes)])      # 内省 type hints / docstring 生成工具
print(asyncio.run(core.run("搜索周报并总结")).final_text)   # 本周周报 2 条。
```

仓库里有一个更完整的版本（两个工具 + 事件流，约 100 行），能直接看到内核替你做决策：

```bash
python examples/quickstart.py
# 工具（自动内省）： ['search_notes', 'archive_note']
# [路由] 选定策略：react
# [工具] search_notes({'keyword': '周报'})
# [工具] archive_note({'title': 'Core 骨架'})
# [完成] 本周周报 3 条，已归档「Core 骨架」。
```

接真实模型只换一行（`[llm]` extra，OpenAI 兼容 DeepSeek / 通义 / OpenAI / Agnes）：

```python
from yai_core import OpenAICompatProvider
model = OpenAICompatProvider()      # 读 OPENAI_API_KEY / OPENAI_BASE_URL / LLM_MODEL
```

用 Claude 系列换 `[anthropic]` extra（同一套 `ModelProvider` 契约，翻译在适配器里做完）：

```python
from yai_core import AnthropicProvider
model = AnthropicProvider()         # 读 ANTHROPIC_API_KEY / ANTHROPIC_MODEL / ANTHROPIC_STRONG_MODEL
```

> 首次运行会看到一条 `ProductionSafetyWarning`：内核在提醒你生产环境要显式配置权限策略。
> 示例为了 30 秒跑通保持默认（全放行），生产配置见
> [`docs/guides/production-permissions.md`](docs/guides/production-permissions.md)。

**想跑全部宿主与全部测试**（克隆仓库，离线，无需 Key）：

```bash
uv venv
uv pip install -e ".[dev,llm,server]"
uv run python scripts/smoke_test.py           # 同一 Core 自适应多个不同宿主
uv run python scripts/demo_governance_loop.py # 治理闭环：请求 → 审批拦截 → 执行 → trace
uv run python scripts/check_all.py            # 全部门禁：lint / 类型 / 测试 / 覆盖率 / 冒烟
```

第一次读代码：[`docs/reading-guide.md`](docs/reading-guide.md) 是学习路线，[`docs/walkthrough/00-index.md`](docs/walkthrough/00-index.md) 是逐行讲解，
[`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) 是**能力与证据索引**（已验证 / 未真机验证 / 不做 三档），
[`docs/DOCUMENT_MAP.md`](docs/DOCUMENT_MAP.md) 是全部文档的总索引。

## 这是什么

YAI 不是又一个聊天机器人，也不是让你照着教程拼装的 Agent 框架。它是一个**跑在你软件进程里的内核**：

- 你把软件里**本来就存在的普通函数**交给它（或接入 MCP / OpenAPI）；
- 它内省这些能力、自动生成工具规格，在收到任务时**自适应**地决定直接回答、调用工具、分步规划，还是向你澄清；
- 能力不足时能**感知缺口、按需发现新工具**；**宿主声明了审批策略的操作**会先请求授权（默认策略为全放行，可用 `auto_approve_tools=False` 或 `PermissionPolicy` SPI 收紧）——每一步都以事件对外可见。

## 适合谁 / 不适合谁

| ✅ 适合你，如果…… | ⛔ 不适合你，如果…… |
|---|---|
| 已有一个能跑的软件，想**低成本加上 Agent 能力**，且不被平台锁定 | 想在网页上**拖拽搭 Agent**、完全不写代码（用可视化 Agent 平台） |
| 想让 AI 调用你软件的**真实功能**，而不是通用闲聊 | 想要开箱即用的**云端托管 / 团队 SaaS** 智能体 |
| 需要可**自托管、可内嵌**、各部件可替换的 Agent 运行时 | 想要无人值守、全自动的 **coding agent**（YAI 的授权闸由宿主声明驱动，可按需收紧） |
| 想边做边学 Agent 内部原理（每个决策可审计、有逐行讲义） | 期望零配置的通用助手——YAI 的价值恰恰在**绑定宿主能力** |

## 和你听过的东西有何不同

|  | 平台<br>可视化 Agent 平台 | 框架<br>编排框架 · 多智能体框架 | **嵌入式内核 · YAI** |
|---|---|---|---|
| 形态 | 注册账号，在平台里搭 | 自己定义 Agent / 工具 / 编排 | **`import` 进现有软件** |
| 要写的 Agent 代码 | — | 多 | **不写 Agent Loop / Planner / 工具选择**（只写业务函数与声明） |
| 部署方式 | 平台托管 | 自己起一个服务 | **随宿主进程，无独立服务** |
| 绑定宿主能力 | 以现成集成 / 插件为主，宿主私有能力通常需自行接入 | 手动接 | **自动内省发现** |
| 内核第三方硬依赖 | — | 通常较多 | **0**（全部可选、懒加载） |

> 数据库类比：平台是云数据库控制台，框架是 ORM，**YAI 是 SQLite** —— 不抢主角，安静地嵌进你的程序。

## 核心能力

| 能力 | 一句话 |
|---|---|
| **能力自发现** | Python 函数 type hints + docstring 自动生成 JSON Schema；外部 **MCP** 工具经 MCP Client（2026-07 无会话 / 鉴权头 / 远端描述净化）、**OpenAPI 3.0/3.1** REST 操作经规范解析，同构接入注册表 |
| **自适应路由** | 任务路由到 `direct / react / plan / clarify`；LLM 分类异常自动回退规则，工具不足时发出 `capability_missing`，决策全程可审计 |
| **自校准学习** | 上下文 bandit 从成败中学习路由，Thompson Sampling 选策略；离线 benchmark 末段 **89.6% vs 规则 73.3%（约 +16pp）**（默认关闭：`learning=None`） |
| **按需发现闭环** | 缺口 → 向发现源要候选 → 注册 → **本轮即可调用**；词法 + 本地 bge-m3 / 云端 embedding 双通道召回，远程 MCP/OpenAPI 源也按缺口保守收窄（空命中回退全量）（默认关闭：不配置发现源就没有 `request_capability`） |
| **长上下文压缩** | 超预算时把旧轮压成摘要、最近完整轮原样保留，模型失败回退硬裁剪——长对话不丢早期目标与事实（默认关闭：`context_compaction=False`） |
| **动态重规划** | 多步计划执行中走不通时，模型调 `replan` 显式回到规划、保留已完成步骤产出修正计划（`plan_revised`）；仅 PLAN 注册、只重排内部计划无副作用、不走授权 |
| **成本感知选档** | 默认走便宜快档 standard，仅规划 / 工具失败纠偏 / 后段卡住才升 strong；选档是确定性规则、不额外花钱，DONE 汇总各档调用数，`cost_aware=False` 可关 |
| **结构化长期记忆** | `remember` / `recall` 主动把事实 / 偏好 / 画像存档并召回；高相似去重合并、重要度加权、落盘 JSON；**批量写入 + 增量倒排，10k 级构建已跑通**；不内置向量记忆，语义召回走 Embedding SPI（默认关闭：`long_memory=False`） |
| **宿主实时状态（现状锚）** | 宿主注册只读快照回调，每次模型调用前注入"此刻"的界面/业务状态（瞬态 system 块）：不进对话历史、不进压缩与长期记忆；单条 / 总量有上限，provider 失败只降级并记诊断 |
| **语言无关宿主（Sidecar）** | `python -m yai_core.sidecar` 用 stdio NDJSON + JSON-RPC 2.0 承载 Agent 会话：初始化、运行、取消、审批/澄清与事件流；宿主工具仍经 MCP/OpenAPI 接入，不新增工具调用通道；附**类型化 Node/TS 客户端**（`clients/node/`） |
| **多模态消息（可选）** | `ChatMessage.parts` 支持文本 / 图片 / 资源引用片段：**默认关闭**（纯文本消息输出逐字不变）；图片内联才"模型看得见"，引用一律渲染成"明说看不到"的占位（绝不静默丢图），落盘只存引用不存图片字节 |
| **安全边界** | 权限三档（全部 / 部分 / 无需审批）；**参数级审批**（宿主写数据就能要"超过这条线要人确认"）；组合工具只编排已注册工具、不执行生成代码；代码生成仅定义 `ToolSandbox` 契约、沙箱由宿主提供 |
| **声明即约束** | 外部能力契约里的执行提示**真的被执行**：调用超时、频率上限（超限不进 handler）、可信主体要求（无主体即拒）都由执行器强制；治理数据只来自注册时的声明，模型参数改不动 |
| **子员工委派** | 根员工可把子任务派给短命子员工：工具白名单 ⊆ 根、权限单调收窄、独立小上下文、带预算与全局并发闸（并行 ≤ 5、嵌套 ≤ 2），结果只回流根、完成即销毁；灵动岛一座岛切换多个彼此隔离的专员 |
| **父子核（有向联邦）** | 宿主层模块：父产品里的核把子产品核声明的工具注册成自己的工具（父 → 子可调、子核无路反调）；grant 限定工具子集 / subject / 有效期，深度 ≤3、扇出、环检测、失败隔离；支持本机 IPC、manifest 热更新、每 edge 配额/统计与子核进程托管；专员对象一行接成子核，usage 可跨核聚合（`max_tokens` 失败关闭） |
| **全程可观测** | 每次策略选择、能力缺口、工具发现 / 组合 / 调用、权限确认都通过统一事件流对外发出 |
| **结构化 tracing** | 可选 `[otel]` extra 在**外侧订阅**事件流，把一次 run 转成一条 OpenTelemetry trace：root span 串起每个工具的子 span（成功 / 失败 / 耗时），自适应决策落为 span event；不改内核、不初始化 exporter，是否接 Jaeger / Tempo / OTLP 由宿主决定 |
| **端到端评测** | 内核自带离线 eval harness：ScriptedModel 真跑完整 Core，量化完成率、工具精确 / 召回、越权与无支撑断言；golden 回归基线 + 非门禁 CI |

<details>
<summary>展开：十个可替换 SPI 契约</summary>

`Model · Channel · Memory · Policy · Discovery · Sandbox · RouteSelector · Embedding · StorageCipher · Resource`
——宿主可替换任意一个，Core 提供零配置默认实现（`StorageCipher` 为可选的落盘加密插槽；`Resource`
是文件/资源访问插槽，内核本体不碰磁盘，内置实现见 `batteries/filesystem.py`）。内核本体始终零第三方硬依赖。

</details>

## 两种用法

### 1）作为库嵌入（三步）

```python
from yai_core import AgentCore, OpenAICompatProvider
import my_app_capabilities as cap                       # 宿主自己的普通业务函数

core = AgentCore.auto(cap, OpenAICompatProvider())      # ① 内省能力，自动注册工具
result = await core.run("搜索本周记录并整理成报告")        # ② 自适应 direct/react/plan/clarify
print(result.final_text)                                # ③ 可交付结果 + 全程事件
```

### 2）灵动岛员工薄壳（`shell/desktop`）

需要一张“脸”的宿主**不必自己写交互窗口**：官方薄壳提供一个常驻浮窗，Qt Quick 真原生渲染、
与各应用内置的 Core 跑在**同一进程**（无本地端口）。

<p align="left">
  <img src="docs/assets/desktop-ball.png" alt="灵动岛引导球：橙色星云球，球内点我提示" width="180">
</p>

- **三态形变**：圆形球（52）→ 悬停向右展开胶囊（440×52）→ 点击向下展开员工面板（440×536），全程可拖动；
- **位置记忆**：拖动后关闭重开，浮窗回到原处；
- **首次引导**：球内“点我” + 橙色星云四态动效，引导一次后不再出现；
- **全局快捷键**：在任意软件按 `Ctrl+Alt+Y` 立刻呼出并展开；
- **离线 / 真实双入口**：桌面快捷方式分别启动离线演示与接真实模型的员工；
- **多专员切换**：一座岛管理销售 / 仓库 / 笔记 / 陪伴多个**彼此隔离**的专员，时间线不丢 ——
  灵动岛只做前台 / 交换机，**不做超级 Agent**；
- **跨核调用可视化**：专员作为父核调用子核（工具名 `前缀__工具名`）时，面板在专员条下方显示
  `CROSS-CORE` 摘要（调用数 / 失败 / tokens），失败变红；聚合逻辑不依赖 Qt，可离线测试。

```bash
uv sync --extra desktop --extra llm
.\.venv\Scripts\python.exe -m shell.desktop            # 离线演示：无 Key 看全部动效
.\.venv\Scripts\python.exe -m shell.desktop --live     # 接真实模型
```

薄壳只做呈现与编排；`shell/employee` 把子员工实现为“收窄工具 + 收窄权限 + 独立上下文 + 预算”的
一次 sub-run（并行 ≤ 5、嵌套 ≤ 2、结果只回流根），**内核不感知界面、也不做多 Agent 框架**。

## 截图墙

<p align="center">
  <img src="docs/assets/hoste-native.png" alt="销售 CRM 原生六视图，不依赖 Core 完整可用" width="45%">
&nbsp;&nbsp;
  <img src="docs/assets/hoste-discovery.png" alt="CRM 嵌入 Core，能力不足时自动发现天气工具并请求授权（该宿主显式声明了审批策略）" width="45%">
</p>

<p align="center"><b>左：</b>软件本来的样子（六个原生视图，无 Core 也完整可用）；
<b>右：</b>嵌入 Core 后，能力不足时自动发现工具、首次调用仍弹授权卡（发现 ≠ 授权）——此处 host_e **显式声明了审批策略**，内核默认策略是全放行。</p>

<p align="center">
  <img src="docs/assets/router-learning-curve.svg" alt="自校准路由学习曲线：bandit 从规则基线爬升到约 90%" width="60%">
</p>

## 示例（由浅入深）

| # | 宿主 | 看什么 |
|---|---|---|
| 1 | `host_a_notes` | 最小接入：普通函数自动变工具 |
| 2 | `host_c_companion` | 换领域即换岗位（AMBRACE 预演） |
| 3 | `host_d_mcp` | 作为 Client 接入外部 MCP Server |
| 4 | `host_f_discovery` | 能力缺口 → 发现 → 本轮可用（静态 / 语义） |
| 5 | `host_g_sandbox` | 教学沙箱：现场造代码工具并执行 |
| 6 | `host_e_sales_crm` | 旗舰：独立 CRM，一个开关嵌入 Core（终端 + 网页，端口 8200） |
| 7 | `host_i_mealie` | 适配真实第三方开源项目（Mealie，REST） |
| 8 | `host_j_actual` | 第三方播种五拍标准线：记账应用 Actual Budget（发现补能力 / 派子员工，网页 8240） |
| 9 | `host_k_multimodal` | 多模态：模型只选图片句柄，宿主负责解析、判作用域 / 有效期 / 大小 |
| 10 | `host_l_sidecar_node` | 语言无关宿主：Node 拉起 sidecar，工具走 Node 的 OpenAPI 服务，审批走反向请求 |
| 11 | `host_m_federation` | 父子核 Phase 1/2：ATM 父核调用文档子核写流水；进程内 `run.py` + 双进程 `ipc_demo.py`（有向、无 Key） |
| 12 | `child_cores` | 两个可安装子核（笔记 / 计算器）+ `hub_demo.py`：父核同时托管两个子进程并跨核调用 |
| 13 | `host_ag_ui_sse` | AG-UI 1.0 SSE 宿主：FastAPI 把 YAI 事件流翻译成标准前端协议 |
| 14 | `host_ag_ui_copilotkit` | 真实 CopilotKit v2 前端：Runtime → HttpAgent → YAI `/agent`（含 tool call + npm build CI） |
| 15 | `host_box_mcp` | Box by Simular 云桌面：MCP 接 36 个 shell/browser/computer 工具（真机冒烟） |
| 16 | `host_mcp_registry` | 官方 MCP Registry 只读发现：搜索 + 显式接入 + 显式调用（不自动安装/连接） |
| 17 | `host_a2a_adapter` | 宿主层 A2A 适配器：远端 Agent → ToolSpec（SSE / OAuth / push 配置，含离线假 server） |
| 18 | `host_o_go_mcp` | Go 宿主经 MCP：最小 Go stdio Server + Python AgentCore 调用（无 Go 时退出码 2；可选 `go build` CI） |
| 19 | `host_p_java_mcp` | Java 宿主经 MCP：零依赖 Java stdio Server + Python AgentCore 调用（无 JDK 时退出码 2；可选 `javac` CI） |

> 目录名保留历史编号（a/c/d/e/f/g/i/j/k/l），不随学习顺序重排，以便与各版材料、讲义路径一致。

## HTTP API（可选，自托管）

FastAPI Battery 提供以下端点；部署方式（Docker / Render Blueprint / VPS + Caddy）见
[`docs/guides/demo-deployment.md`](docs/guides/demo-deployment.md)。

```bash
GET  /health                  # {"status":"ok", ...}
GET  /v1/tools                # 当前宿主自动发现的工具清单
POST /v1/agent/run            # {"task": "..."} -> 事件流 + 最终结果
```

可选环境变量（持久化记忆、历史裁剪 / TTL、限流等）见 [`.env.example`](.env.example) 与 [`docs/architecture.md`](docs/architecture.md)。
可选自托管镜像：`ghcr.io/gi-tuu/yai-agent-core:latest`（tag 推送自动构建，见 [`docs/guides/demo-deployment.md`](docs/guides/demo-deployment.md)）。

## 版本路线

- **v0.1 – v0.3（已完成）**：函数内省、规则 / LLM 路由、Agent Loop、SPI 默认实现、MCP Client、SQLite 持久化、OpenAPI 发现、历史裁剪与限流、容器化部署
- **v0.4 – v0.6（已完成）**：能力缺口感知与 ToolDiscovery 闭环、host_e CRM 零改造嵌入、权限三档、组合工具、双通道语义发现、执行中动态发现
- **v0.7（已完成）**：自校准路由 contextual bandit（离线 +16pp）、代码工具注册 / TTL / 授权闸、子进程教学沙箱、灵动岛员工薄壳
- **v0.8（已完成）**：上下文摘要压缩、MCP/OpenAPI 动态发现源与多源聚合、SQLite KV TTL、Docker 沙箱适配器、API Key 鉴权 / 限流 / 响应守卫、发布 PyPI、CI 安全加固（CodeQL、OpenSSF Scorecard、mypy、覆盖率门禁）
- **v0.9（已完成）**：动态重规划 `replan`、成本·延迟感知选档 `tiering`（standard/strong 自动换挡 + DONE 成本汇总）；长期记忆语义召回与任务起始主动注入、落盘加密第九 SPI `StorageCipher`；结构化 tracing（OpenTelemetry）与 metrics / readiness、任务级预算熔断；子员工预算与全局并发闸；第三方播种五拍标准线（`host_j` 零改造嵌入真实记账应用 Actual Budget）
- **v0.10（已完成）**：治理声明随能力清单跨进程、工具硬超时 `tool_timeout` 与 `aclose` 统一收尾、Anthropic 模型后端、第十个 SPI `ResourceProvider`、ACC 兼容层、审批-执行-审计同源与声明式脱敏、全局限流兜底
- **v0.11（已完成）**：原生参数级审批（ACC 降级为互操作 shim）、`risk` / `scope` 随事件发出、资源作用域闸 `filesystem_gate`、PEP 563 注解解析修正
- **v0.12（已完成）**：八处"静默失效"安全加固、ACC 执行提示由执行器真正强制、多模态消息契约 `ChatMessage.parts`、能力清单 `manifest_version` 升 2、certifi 关键漏洞修复
- **v0.13（已完成）**：入参 schema 子集 4→13 个关键字、多模态三处落地（成本口径 / 能力探测 / `host_k` 样板）、组合工具版本仓库、跨层对抗性证据、POSIX `O_NOFOLLOW` 收窄竞态窗口
- **v0.14（已完成）**：执行约束覆盖全部路径、入参校验成为所有调用的共同下限、`strict_direct` 严格模式、`capability_health()` 接入体检、可信变更预览 `ChangePreview`、执行收据与进程内幂等
- **v0.15（已完成）**：宿主实时状态（现状锚）注入、执行治理加固（幂等重放不再绕过权限收紧、预览 token 收窄到相关状态）、路由 benchmark 留出集 / 冻结学习评测接入 CI
- **v0.16（已完成）**：语言无关宿主接入 Sidecar 会话控制协议（stdio NDJSON + JSON-RPC 2.0，工具面仍走 MCP / OpenAPI）
- **v0.17（已完成）**：Node 宿主样例真实拉起 sidecar、CI 跑真实 MCP / stdio 路径、陪伴宿主接入状态源
- **v0.18（已完成）**：桌面陪伴专员接入 HostStateProvider，现状锚在真实 live factory 上验证
- **v0.19（已完成）**：销售 CRM「当前选中客户」接入 HostStateProvider，网页与桌面跨进程读同一状态
- **v0.20（已完成）**：桌面壳视觉重构（Optical Obsidian / Braun Signal Orange），球 / 胶囊 / 面板共用四态星云
- **v0.21.0（已完成）**：Office 文档文本抽取 Battery（docx / xlsx / pptx 零依赖，PDF 走可选 extra）、桌面星云动效按设计稿对齐（按真实 dt 积分，修正漂移速度）
- **v0.22.0（已完成）**：全面体检整改批次——红线 1（内核零第三方硬依赖）补上全库守门测试、`CODE_TOOL_RETIRED` 从死事件变成真事件、sdist 自带测试从 21 个收集错误修到 0（包内跑全量 exit 0）、依赖 CVE 清零、中英门面的事实与措辞全量校准
- **v0.22.1（已完成）**：审计整改第二批次——工具执行语义收紧（坏 JSON 参数拒绝、幂等重放复核权限依赖、组合超时逐步骤下发）、上下文/重规划/关闭语义修正、SQLite 备份恢复原子替换、子员工权限逐层叠加、**修掉 Python 3.11 上被 `asyncio.wait_for` 吞掉的外部取消**、sdist 包内断链 12→0；Release 起上传 provenance 资产
- **v0.23.0（已完成）**：把「能当场验证」做进仓库——`demo_governance_loop.py` 一条命令跑完治理闭环、`check_all.py` 一条命令跑完全部门禁、`docs/IMPLEMENTATION_STATUS.md` 能力与证据索引；桌面星云粒子数可配置（`ui/nebulaParticles`，默认 260）
- **v0.25.0（已完成）**：生产就绪批次——复审 8 类加固、外发闸边界、生产安全默认值、sidecar 身份绑定、AgentDojo 重复采样与多攻击、生产宿主示例；v0.24.0 把「可信」做进三个层面——提示缓存（Anthropic 输入成本）、工具输出按不可信数据处理 + 离线注入回归集、执行收据哈希链与**权限拒绝成为可见事件**；另加并行摘要压缩与任务锚点（长会话）
- **v1.0.0（已完成，当前发布版本）**：上下文 token 成本与工具 schema 预算成本缓存加速、动态工具 schema 同步与 Unreleased 累积能力汇总首个 1.0 大版本
- **v0.62.9（已完成）**：修复宿主在运行中直接注册/注销工具（如宿主层 `load_tools` 装载外部 MCP 工具）后，ReAct 循环后续轮次仍发送旧 `tools_schema` 的断链问题——每轮模型调用前按注册表 `schema_signature()` 增量同步模型可见工具列表，保持原有聚焦集合不被意外撑爆
- **v0.62.8（已完成）**：经济上下文预算（schema 计入预算）与前缀缓存友好的尾部瞬态注入、可配置 `context_max_chars` / `context_max_tokens` 预算、Anthropic thinking 跨轮回传
- **v0.62.7（已完成）**：Sidecar 入口 `yai-core-server`（默认 0 工具、opt-in 写工具、`/v1/shutdown`）
- **v0.62.6（已完成）**：M7 Core run context / cancel
- **v0.62.5**：Native Bridge 配置拆分
- **v0.62.4（已完成）**：审批预览 + 工具准入拆分
- **v0.62.3（已完成）**：幂等重放 cache_lookup 拆分
- **v0.62.2（已完成）**：AstStreamState + astream 拆分
- **v0.62.1（已完成）**：ReActState + IdempotencyCache 状态对象拆分
- **v0.62.0（已完成）**：AgentLoop 规划拆分（PlanningMixin）
- **v0.61.0（已完成）**：Native Bridge 拆分（bridge_errors/framing）
- **v0.60.0（已完成）**：巨型模块拆分第二批（loop protocol/executor result/composite）
- **v0.59.0（已完成）**：巨型模块拆分第一批（types/receipts/governance、vault/note/lock/tools）
- **v0.58.0（已完成）**：Composite 在途收据 + Sidecar 强制终止边界
- **v0.57.0（已完成）**：Sidecar 超时收尾 degraded + composite 在途 TOOL_CALL
- **v0.56.0（已完成）**：Federation per-parent token + session 工厂并行创建
- **v0.55.0（已完成）**：API session 所有权 + 活跃 session 保护；Federation fail-closed allowlist；XFF CIDR；Mermaid 渲染
- **v0.54.1（已完成）**：Go 示例真实运行修复；真实 Chromium/Windows UIA/API 并发验证
- **v0.54.0（已完成）**：审计剩余项：可信代理 XFF、composite 在途事件、AgentCore 重入保护、sidecar 断管清理
- **v0.53.0（已完成）**：FastAPI 会话隔离（session_id/core_factory）+ Federation subject 签名绑定
- **v0.52.0（已完成）**：深度审计修复：Registry host 复核、tool_call id 防重、Desktop shutdown/Memory 耐久性、MCP/Sidecar/Browser/Federation/Egress 加固
- **v0.51.0（已完成）**：A2A PKCE + state 校验；desktop worker-loop 偶发修复
- **v0.50.0（已完成）**：A2A authorization-code / device-code OAuth + Go 示例可选 `go build` CI
- **v0.49.0（已完成）**：A2A OAuth2/push + Registry digest pin + Go 示例 + 离屏 QML 测试 + CONTRIBUTING 真机章节
- **v0.48.0（已完成）**：A2A SSE 流式 + Registry 信任策略（域名 allowlist / secret 默认值拒绝 / 验签钩子）
- **v0.47.0（已完成）**：A2A 宿主适配器示例（远端 Agent → ToolSpec）+ Registry 显式接入/调用示例
- **v0.46.0（已完成）**：MCP Registry 只读发现（搜索 + 显式配置）+ A2A 1.0 定位文档（内核不做 Multi-Agent）
- **v0.45.1（已完成）**：英文化收尾（CHANGELOG.en、44 篇 release notes 英文摘要、DOCUMENT_MAP.en）
- **v0.45.0（已完成）**：LoCoMo 评分增强（时序归一化 F1 0.387 / LLM judge 0.424）
- **v0.44.0（已完成）**：LoCoMo 端到端记忆问答（BGE-M3 + 真实模型；可回答类 F1 0.348 / EM 0.193）
- **v0.43.0（已完成）**：LoCoMo 词法 vs BGE-M3 语义对照（R@5 0.3482 → 0.5067；RRF 混合 MRR 0.4361）
- **v0.42.3（已完成）**：27 秒演示 GIF（CopilotKit → AG-UI 事件 → Box 云桌面）+ Box 真机截图
- **v0.42.2（已完成）**：CopilotKit 示例真实 tool call + npm build CI（`npm ci` / `npm run build` 防前端腐化）
- **v0.42.1（已完成）**：Box 电脑操作验收脚本 A–D（读屏 / GUI 键入 / 浏览器写 / 清理，真机全 PASS）
- **v0.42.0（已完成）**：**Box by Simular 真机接入**（MCP 36 工具：云 shell / Chrome / computer；`absent → running → shell → example.com` 验证）
- **v0.41.0（已完成）**：**真实 CopilotKit v2 前端 demo**（CopilotKit Runtime → HttpAgent → YAI `/agent`，AG-UI SSE 端到端验证 + 截图）
- **v0.40.0（已完成）**：LoCoMo 风格离线记忆基准（10 对话 / 1,973 QA，纯词法 Recall@5 0.3482 / MRR 0.2927）+ 合成 fixture 回归；数据集不随包分发
- **v0.39.0（已完成）**：AG-UI 1.0 适配器（事件流 → SSE 标准前端协议）+ FastAPI 示例；中英指南与 10 项离线回归
- **v0.38.0（已完成）**：MCP 2026-07-28 无会话兼容 + URL 鉴权（`headers` / `token_env`）+ **工具描述投毒防护**（远端描述净化 / `trust_tool_descriptions=False` 隐藏），真实本地 stateless HTTP 回归
- **v0.37.0（已完成）**：good-first 认领流程（`claimed` 标签 + 模板）、国际面双语文档 30 对（含防回退守卫）、OpenAPI 3.1 离线示例（社区贡献）
- **v0.36.0（已完成）**：`scripts/smoke_test.py --json` 机器可读两宿主冒烟（社区贡献，失败仍检查另一宿主、退出码 0/1 明确）+ 文档实测行修正
- **v0.35.0（已完成）**：灵动岛面板跨核调用可视化（`CROSS-CORE` 摘要，失败变红）+ 桌面包惰性导出（CI 无 PySide 也能测纯逻辑）+ 5 个 good-first-issue 种子
- **v0.34.0（已完成）**：真机可信度——非阻塞 nightly（每日 03:17 UTC）在真实 Chromium 与 Windows UIA 上跑回归；本机复验三脚本全绿（UIA ok / charmap 12/12 / browser 11 receipts）
- **v0.33.0（已完成）**：父子核生态落地——专员对象一行接成子核（`attach_specialists`）、usage 跨核聚合与 `max_tokens` 失败关闭、两个可安装子核示例（笔记 / 计算器）+ 双进程 hub demo；联邦测试 32 例
- **v0.32.0（已完成）**：互操作批次——OpenAPI 3.1 / JSON Schema 2020-12 兼容矩阵（未翻译构造只记 notes）、类型化 Node/TS sidecar 客户端（`clients/node/`，5 例离线测试）、GHCR 容器镜像（tag 推送自动发布，provenance + SBOM）
- **v0.31.0（已完成）**：长期记忆 10k 规模——`remember_many()`/`batch()` 批量写入、增量倒排索引、去重 token 缓存与预筛；10,000 条构建 45.4s、检索 P50 17.6ms（旧实现 1,000 条就要 79.8s）
- **v0.30.0（已完成）**：有向父子核 Phase 3（生态运维）——manifest 热更新、每 edge 配额与调用统计、子核注销、`ManagedChild` 进程托管；联邦测试 27 例。内核零改动
- **v0.29.0（已完成）**：有向父子核 Phase 2（本机 IPC）——`ChildServer`/`LinkChild`、发现文件 + 握手 token + HMAC grant、双进程 demo 与 7 例 IPC 回归；父核与子核可在不同进程/产品里运行，子核退出后调用失败关闭。内核零改动`n- **v0.28.0（已完成）**：有向父子核 Phase 1（进程内）——父产品里的核把子产品核声明的工具注册成自己的工具，子核无路反调；grant 限定工具子集/主体/有效期，双防线治理、深度/扇出/环检测、失败隔离；新增 `examples/host_m_federation` 离线示例。内核零改动，本机 IPC 为 Phase 2
- **v0.27.3（已完成）**：文档与设计批次——文档站上线（mkdocs-material + GitHub Pages，179 页）、docs 内 23 处仓库根链接站点化、新增有向父子核设计（ADR 0008 + 协议 v1 设计稿）；内核行为无变化
- **v0.27.2（已完成）**：采用面批次——中英 README 首屏改为「30 秒可跑」，新增 `examples/quickstart.py` 零 Key 示例（两个工具 + 事件流，含子进程回归测试）；浏览器侧"显式但宽松"策略也发 `BrowserSecurityWarning`（`BrowserPolicy.origins_unrestricted`），与桌面侧口径对齐
- **v0.27.1（已完成）**：安全补丁批次——桌面进程白名单由 PID 前缀匹配收紧为**精确匹配**，新增映像名 / 完整路径两种进程身份声明；仅标题白名单不再算安全边界（`secure()` 拒绝、显式宽松策略也告警）；`WindowInfo` 携带真实进程映像，被禁窗口的进程信息不进入模型上下文。全量 2386 项测试、内核覆盖率 93.12%，真机 `charmap.exe` 12/12
- **v0.27.0（已完成）**：真实可靠性批次——MemoryVault/Bridge 并发写入 fail-closed、Browser/Desktop 安全默认值与重定向保护、浏览器执行路径 ADR 与受控 E2E、验收证据最终限幅、Windows 真实 UIA 与下拉选择、记忆评测扩量（114 条/60 query）、Windows 便携安装器/固定扩展 ID/升级回滚、MCP CDP 启动器。逐项证据与未验证边界见 [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md)
- **v0.26.0（已完成）**：把执行能力做成可选适配器——Browser Provider（快照引用 / 来源闸 / 统一治理；真实 Chromium 验证）/ Windows Desktop Provider（UIA / 焦点保护 / 用户接管 / 本机真机冒烟）、Outcome Verification 契约（执行收据与任务验收分离）、浏览器扩展 + Native Messaging Bridge（Chrome/Edge 真机加载验证）、P0 记忆损坏安全与 Provider 路由治理。全部为独立可选模块，内核仍零第三方硬依赖；逐项证据与未验证边界见 [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md)
- **下个版本候选（未排序）**：跨实例分布式限流、生产级沙箱适配器递进（gVisor / 微 VM / 远程执行）、组合工具的可视化编排（宿主侧）、多模态资源引用的宿主侧解析器推广
- **v1.0（规划中）**：作为 AI Companion 项目 [AMBRACE](https://github.com/Gi-Tuu/AMBRACE) 的 Agent 内核回流嵌入

## 许可证

MIT · [Gi-Tuu](https://github.com/Gi-Tuu)
