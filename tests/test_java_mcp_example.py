"""#220：Java 示例的环境分支与纯函数（离线，不依赖真实 JDK）。

CI 的 Python 矩阵不装 JDK，所以这里**从不**真的调用 javac / java：
- 无 JDK / 只有 JRE / JDK 过旧：用 monkeypatch 替身 which 与版本探测，断言退出码 2 与安装指引；
- 编译失败：替身 javac 进程结果，断言退出码 1；
- 其余是不碰子进程的纯函数与"Python 侧 ↔ Main.java 契约"的静态检查。
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from examples.host_p_java_mcp import run as java_run

from yai_core.types import AgentEvent, EventType

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "examples" / "host_p_java_mcp" / "run.py"
JAVA_SOURCE = ROOT / "examples" / "host_p_java_mcp" / "Main.java"
FAKE_JDK = {"java": "/opt/jdk/bin/java", "javac": "/opt/jdk/bin/javac"}


def _fake_which(names: dict[str, str | None]):
    """替身 shutil.which：按名字查表，查不到返回 None。"""

    def which(cmd: str, *_args, **_kwargs):
        return names.get(cmd)

    return which


# ------------------------------------------- 无 JDK 分支（退出码 2 + 可操作提示）


def test_find_jdk_reports_each_tool_separately(monkeypatch) -> None:
    monkeypatch.setattr(java_run.shutil, "which", _fake_which(FAKE_JDK))
    assert java_run.find_jdk() == (FAKE_JDK["java"], FAKE_JDK["javac"])
    monkeypatch.setattr(java_run.shutil, "which", _fake_which({"java": FAKE_JDK["java"]}))
    assert java_run.find_jdk() == (FAKE_JDK["java"], None)
    monkeypatch.setattr(java_run.shutil, "which", _fake_which({}))
    assert java_run.find_jdk() == (None, None)


def test_missing_jdk_returns_actionable_exit_code(monkeypatch, capsys) -> None:
    monkeypatch.setattr(java_run.shutil, "which", _fake_which({}))
    monkeypatch.setattr(java_run, "javac_major_version", lambda _javac: pytest.fail("不该探测版本"))
    assert asyncio.run(java_run.main()) == 2
    err = capsys.readouterr().err
    assert "未找到 java / javac 命令" in err
    assert "JDK 17+" in err
    assert java_run.JAVA_INSTALL in err
    assert "不装 JDK 不影响核心库使用" in err


def test_jre_only_is_reported_as_missing_jdk(monkeypatch, capsys) -> None:
    # 只有 java、没有 javac（只装了 JRE）：同样是退出码 2，提示要点名 javac
    monkeypatch.setattr(java_run.shutil, "which", _fake_which({"java": FAKE_JDK["java"]}))
    monkeypatch.setattr(java_run, "javac_major_version", lambda _javac: pytest.fail("不该探测版本"))
    assert asyncio.run(java_run.main()) == 2
    err = capsys.readouterr().err
    assert "未找到 javac 命令" in err
    assert "`javac` 必需" in err


@pytest.mark.parametrize(
    ("major", "expected_reason"),
    [(11, "检测到 JDK 11"), (8, "检测到 JDK 8"), (None, "无法识别 javac 版本")],
)
def test_old_or_unknown_jdk_returns_install_hint(monkeypatch, capsys, major, expected_reason):
    monkeypatch.setattr(java_run.shutil, "which", _fake_which(FAKE_JDK))
    monkeypatch.setattr(java_run, "javac_major_version", lambda _javac: major)
    assert asyncio.run(java_run.main()) == 2
    err = capsys.readouterr().err
    assert expected_reason in err
    assert java_run.JAVA_INSTALL in err


def test_missing_jdk_subprocess_exit_code() -> None:
    # 与 Go 示例测试同口径：真实子进程 + 空 PATH，脚本必须自己走到退出码 2
    env = os.environ.copy()
    env["PATH"] = ""
    env["PYTHONIOENCODING"] = "utf-8"  # 提示是中文，固定编码便于断言
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert completed.returncode == 2
    output = completed.stdout + completed.stderr
    assert java_run.JAVA_INSTALL in output
    assert "JDK 17+" in output


# ------------------------------------------- 编译失败（退出码 1）


def test_compile_failure_exits_1_and_forwards_javac_diagnostics(monkeypatch, capsys) -> None:
    monkeypatch.setattr(java_run.shutil, "which", _fake_which(FAKE_JDK))
    monkeypatch.setattr(java_run, "javac_major_version", lambda _javac: 17)
    failed = subprocess.CompletedProcess(
        args=["javac"], returncode=1, stdout=b"", stderr=b"Main.java:1: error"
    )
    monkeypatch.setattr(java_run, "compile_server", lambda _javac, _classes: failed)
    monkeypatch.setattr(
        java_run, "McpToolBridge", lambda *_a, **_k: pytest.fail("编译失败后不该拉起 MCP Server")
    )
    assert asyncio.run(java_run.main()) == 1
    err = capsys.readouterr().err
    assert "javac 编译 Main.java 失败" in err
    assert "Main.java:1: error" in err


# ------------------------------------------- 纯函数


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("javac 17.0.19", 17),
        ("javac 21", 21),
        ('openjdk version "17.0.19" 2026-04-21', 17),
        ('openjdk version "21.0.2" 2024-01-16 LTS', 21),
        ("javac 1.8.0_292", 8),
        ('java version "1.8.0_292"', 8),
        ("Picked up JAVA_TOOL_OPTIONS: -Xmx2g\njavac 11.0.22", 11),
        ("", None),
        ("some unrelated text", None),
    ],
)
def test_parse_java_major_version(text, expected) -> None:
    assert java_run.parse_java_major_version(text) == expected


def test_install_hint_states_the_requirement() -> None:
    hint = java_run.install_hint("检测到 JDK 11")
    assert hint.startswith("检测到 JDK 11。这个示例需要 JDK 17+")
    assert java_run.JAVA_INSTALL in hint


def test_compile_command_uses_utf8_source_and_target_dir(tmp_path) -> None:
    cmd = java_run.compile_command(FAKE_JDK["javac"], tmp_path)
    assert cmd[0] == FAKE_JDK["javac"]
    # -encoding UTF-8：Main.java 含中文，JDK 17 在中文 Windows 上默认按 GBK 解码源码
    assert cmd[cmd.index("-encoding") + 1] == "UTF-8"
    assert cmd[cmd.index("-d") + 1] == str(tmp_path)
    assert cmd[-1] == str(java_run.SOURCE)


def test_server_args_launch_main_from_classes_dir(tmp_path) -> None:
    assert java_run.server_args(tmp_path) == ["-classpath", str(tmp_path), "Main"]
    assert java_run.SOURCE.name == "Main.java"


def _tool_event(**data) -> AgentEvent:
    return AgentEvent(EventType.TOOL_RESULT, {"tool": java_run.TOOL_NAME, **data})


def test_tool_outcome_success() -> None:
    events = [
        AgentEvent(EventType.TOOL_CALL, {"tool": java_run.TOOL_NAME}),
        _tool_event(ok=True, preview="TK-2001 · open", truncated=False),
    ]
    assert java_run.tool_outcome(events) == (True, "TK-2001 · open")


def test_tool_outcome_failure_wins_over_final_text() -> None:
    # ScriptedModel 照样给出最终回答，所以成败只看 tool_result 事件
    events = [_tool_event(ok=False, error="MCP 工具返回错误")]
    assert java_run.tool_outcome(events) == (False, "MCP 工具返回错误")


def test_tool_outcome_ignores_other_tools_and_reports_missing() -> None:
    other = AgentEvent(EventType.TOOL_RESULT, {"tool": "lookup_order", "ok": True, "preview": "x"})
    ok, detail = java_run.tool_outcome([other, AgentEvent(EventType.DONE, {})])
    assert ok is False
    assert java_run.TOOL_NAME in detail and "tool_result" in detail


# ------------------------------------------- Python 侧 ↔ Main.java 契约（静态）


def test_java_source_is_self_contained_and_launchable() -> None:
    source = JAVA_SOURCE.read_text(encoding="utf-8")
    imports = re.findall(r"^import\s+(?:static\s+)?([\w.]+)", source, flags=re.M)
    assert imports, "Main.java 应该有 import"
    # 零第三方依赖：只允许 JDK 自带包
    assert {name.split(".")[0] for name in imports} <= {"java", "javax"}, imports
    assert "public final class Main" in source  # 与 run.py 的 MAIN_CLASS 对应
    assert "public static void main(String[] args)" in source
    # JDK 17 不默认 UTF-8：stdin/stdout 必须显式指定编码，中文工单才能正确往返
    assert source.count("StandardCharsets.UTF_8") >= 2


def test_java_server_exposes_the_tool_run_py_calls() -> None:
    source = JAVA_SOURCE.read_text(encoding="utf-8")
    assert f'String TOOL_NAME = "{java_run.TOOL_NAME}"' in source
    assert f'"{java_run.TICKET_ID}"' in source  # 脚本里要查的工单在 Java 侧存在
