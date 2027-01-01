# host_p_java_mcp · Java 宿主经 MCP 接入

[English](README.en.md) · **简体中文**

一个**零第三方依赖**的 Java stdio MCP Server（`initialize` / `tools/list` / `tools/call`），
由 Python 侧 `AgentCore` 通过 MCP Client 拉起并调用 `lookup_ticket`。
与 [Go 示例](../host_o_go_mcp/README.md)一一对应：换的是宿主语言，接入路径不变。

```bash
# 需要 JDK 17+（含 javac）；在仓库根运行
uv run python examples/host_p_java_mcp/run.py
```

没有 JDK（或版本低于 17）时脚本会打印安装指引并退出码 **2**（不会尝试联网安装）。
退出码口径：`0` 跑通；`2` 环境不具备（缺 `java`/`javac`、只装了 JRE、JDK 过旧）；`1` 编译失败或工具调用失败。

## 结构

| 文件 | 作用 |
|---|---|
| `Main.java` | 最小 Java MCP Server：换行分隔 JSON-RPC，提供 `lookup_ticket`。JDK 没有 JSON API，文件内自带最小的 JSON 读写 |
| `run.py` | 检查 JDK → `javac` 编译到临时目录 → `McpToolBridge` 拉起 `java` → 注册工具 → ScriptedModel 调一次 |

## Java 侧要点

- **UTF-8 要显式指定**：JDK 17 不默认 UTF-8（JEP 400 自 18 起），所以 stdin/stdout 都显式用 UTF-8 读写，
  `javac` 也要带 `-encoding UTF-8`（`Main.java` 含中文工单）；
- **stdout 只放协议消息**：每条消息以 `\n` 结尾并立刻 flush；其它输出一律不走 stdout；
- **读到 EOF 干净退出**（MCP 客户端关闭 stdin 即结束子进程）；
- **JSON 转义**：引号、反斜杠、换行、控制字符、中文、emoji 代理对都按 JSON 规范处理，请求 `id` 原样回显。

## MCP 边界

- Java Server 只暴露 MCP 工具面；工具在 YAI 里仍是普通 `ToolSpec(source="mcp")`；
- 协议里没有新的工具调用通道，Python 侧的路由/权限/审计全部照旧；
- 这是**示例**，不加入 Python CI 必跑矩阵；`.github/workflows/java-example.yml` 仅在示例变更时跑
  `javac` 编译 + `run.py`（可选 job）。

## 已知边界

- 已用 Temurin JDK 17.0.19（Windows）实跑通过；`run.py` 的无 JDK 分支也有离线测试；Python CI 不要求本机安装 JDK；
- `run.py` 把 `Main.java` 编译到临时目录，仓库里不留 `.class`；
- Java Server 只实现示例所需的最小方法集，不追求完整 MCP 兼容。
