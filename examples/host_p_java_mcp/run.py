"""Java stdio MCP Server 的 Python 宿主示例。

前置：JDK 17+（需要 `javac` 编译 Main.java）。没有 JDK（或版本过低）时脚本给出安装指引
并以退出码 2 结束；编译失败或工具调用失败退出码 1。
"""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from yai_core import (  # noqa: E402
    AgentCore,
    EventType,
    ModelResponse,
    ScriptedModel,
    ToolCallRequest,
)
from yai_core.integrations.mcp import McpServerConfig, McpToolBridge  # noqa: E402
from yai_core.types import AgentEvent  # noqa: E402

SOURCE = HERE / "Main.java"
MAIN_CLASS = "Main"
TOOL_NAME = "lookup_ticket"
TICKET_ID = "TK-2001"
MIN_JDK_MAJOR = 17
JAVA_INSTALL = "https://adoptium.net/temurin/releases/"


def find_jdk() -> tuple[str | None, str | None]:
    """返回 (java, javac) 的完整路径，找不到的为 None（只装了 JRE 时 javac 为 None）。"""
    return shutil.which("java"), shutil.which("javac")


def parse_java_major_version(text: str) -> int | None:
    """从 `javac -version` / `java -version` 的输出里取主版本号；取不到返回 None。

    兼容两种写法：`javac 17.0.19`、`openjdk version "21.0.2" 2024-01-16`，
    以及 JDK 8 的旧式记法 `javac 1.8.0_292`（→ 8）。
    """
    match = re.search(r'(?:javac|version)\s+"?(\d+)(?:\.(\d+))?', text)
    if match is None:
        return None
    major, minor = int(match.group(1)), match.group(2)
    if major == 1 and minor is not None:  # 旧式 1.x 记法
        return int(minor)
    return major


def javac_major_version(javac: str) -> int | None:
    """实际运行 `javac -version` 取主版本号；命令失败或输出无法识别返回 None。"""
    completed = subprocess.run(
        [javac, "-version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        return None
    return parse_java_major_version(completed.stdout + completed.stderr)


def install_hint(reason: str) -> str:
    return (
        f"{reason}。这个示例需要 JDK {MIN_JDK_MAJOR}+（`javac` 必需，只装 JRE 不够）；"
        "安装指引：" + JAVA_INSTALL + "\n"
        "不装 JDK 不影响核心库使用，这只是可选的多语言示例。"
    )


def compile_command(javac: str, classes_dir: Path) -> list[str]:
    """javac 命令行：源码按 UTF-8 解码（Main.java 含中文），字节码输出到指定目录。"""
    return [javac, "-encoding", "UTF-8", "-d", str(classes_dir), str(SOURCE)]


def server_args(classes_dir: Path) -> list[str]:
    """`McpServerConfig(command=<java>, args=...)` 的参数：从编译目录启动 Main 类。"""
    return ["-classpath", str(classes_dir), MAIN_CLASS]


def compile_server(javac: str, classes_dir: Path) -> subprocess.CompletedProcess:
    """把 Main.java 编译到 classes_dir（临时目录，仓库里不留 .class）；返回 javac 进程结果。"""
    return subprocess.run(compile_command(javac, classes_dir), capture_output=True, check=False)


def tool_outcome(events: list[AgentEvent]) -> tuple[bool, str]:
    """从事件流里找 TOOL_NAME 的工具结果，返回 (是否成功, 展示文本)。

    ScriptedModel 不管工具成败都会给出最终回答，所以退出码不能只看 final_text。
    """
    for event in events:
        if event.type != EventType.TOOL_RESULT or event.data.get("tool") != TOOL_NAME:
            continue
        if event.data.get("ok"):
            return True, str(event.data.get("preview", ""))
        return False, str(event.data.get("error") or "tool call failed")
    return False, f"事件流里没有 {TOOL_NAME} 的 tool_result 事件"


def _print_javac_diagnostics(completed: subprocess.CompletedProcess) -> None:
    """原样转发 javac 输出：诊断信息用平台编码（Windows 上 JDK 17 多为 GBK），不按 UTF-8 硬解。"""
    data = (completed.stderr or b"") + (completed.stdout or b"")
    stream = getattr(sys.stderr, "buffer", None)
    if stream is not None:
        stream.write(data)
        stream.flush()
    else:  # pragma: no cover - 只有被替换过的标准错误流会走到这里
        sys.stderr.write(data.decode("utf-8", "replace"))


def _make_output_safe() -> None:
    """非 UTF-8 控制台（如 Windows cp1252）下，中文打印不应把示例炸掉：无法编码的字符转义显示。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


async def main() -> int:
    java, javac = find_jdk()
    missing = [name for name, path in (("java", java), ("javac", javac)) if path is None]
    if missing:
        print(install_hint("未找到 " + " / ".join(missing) + " 命令"), file=sys.stderr)
        return 2
    major = javac_major_version(javac)
    if major is None or major < MIN_JDK_MAJOR:
        reason = f"检测到 JDK {major}" if major is not None else "无法识别 javac 版本"
        print(install_hint(reason), file=sys.stderr)
        return 2

    # 编译到临时目录：仓库里不留 .class；bridge 关闭（java 子进程退出）后再清理。
    with tempfile.TemporaryDirectory(prefix="yai-java-mcp-") as tmp:
        classes_dir = Path(tmp)
        compiled = compile_server(javac, classes_dir)
        if compiled.returncode != 0:
            print("javac 编译 Main.java 失败：", file=sys.stderr)
            _print_javac_diagnostics(compiled)
            return 1
        bridge = McpToolBridge(
            McpServerConfig(alias="java_demo", command=java, args=server_args(classes_dir))
        )
        specs = await bridge.connect()
        try:
            print("tools:", [spec.name for spec in specs])
            model = ScriptedModel(
                [
                    ModelResponse(
                        content="",
                        tool_calls=[
                            ToolCallRequest(
                                id="c1",
                                name=TOOL_NAME,
                                arguments={"ticket_id": TICKET_ID},
                            )
                        ],
                    ),
                    ModelResponse(content="Java MCP 工单查询完成。"),
                ]
            )
            core = AgentCore(model)
            core.register_tools(specs)
            result = await core.run(f"查一下工单 {TICKET_ID}")
            ok, detail = tool_outcome(result.events)
            if not ok:
                print("工具调用失败：", detail, file=sys.stderr)
                return 1
            print("final:", result.final_text)
            print("tool result:", detail)
            return 0
        finally:
            await bridge.aclose()


if __name__ == "__main__":
    _make_output_safe()
    raise SystemExit(asyncio.run(main()))
