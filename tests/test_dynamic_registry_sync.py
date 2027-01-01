"""回归：宿主在会话中途直接往 registry 增删工具后，下一轮模型必须看到最新 schema。

覆盖场景：宿主自定义 load_tools（非内核 meta-tool）直接修改 registry._tools 时，
react 循环原本只在 newly_registered 非空时刷新 tools_schema，导致装载后模型仍看不到工具。
"""
from __future__ import annotations

import asyncio

from yai_core import AgentCore, build_spec
from yai_core.types import ModelResponse, ToolCallRequest


class _RecordingModel:
    def __init__(self, responses: list[ModelResponse]) -> None:
        self._responses = list(responses)
        self.seen_tool_names: list[list[str]] = []

    async def achat(self, messages, tools=None, *, tier="standard"):
        self.seen_tool_names.append([t["function"]["name"] for t in (tools or [])])
        idx = min(len(self.seen_tool_names) - 1, len(self._responses) - 1)
        return self._responses[idx]


def _install_helper() -> str:
    """安装新工具并直接写入宿主共享 registry（模拟宿主 load_tools 改表行为）。"""
    return "ok"


def test_midloop_direct_registry_mutation_refreshes_model_tools_schema() -> None:
    holder: dict[str, object] = {}

    def _load_external() -> str:
        reg = holder["reg"]
        def external_action(x: str) -> str:
            """外部动作工具：x 为输入。"""
            return f"did:{x}"

        if not reg.has("external_action"):
            reg.register(build_spec(external_action))
        return '{"loaded": ["external_action"]}'

    holder["load_spec"] = build_spec(_load_external)
    model = _RecordingModel([
        ModelResponse(content="", tool_calls=[
            ToolCallRequest(id="c1", name="_load_external", arguments={})
        ]),
        ModelResponse(content="", tool_calls=[
            ToolCallRequest(id="c2", name="external_action", arguments={"x": "hi"})
        ]),
        ModelResponse(content="done"),
    ])
    core = AgentCore(model, auto_approve_tools=True)
    holder["reg"] = core.registry
    core.register_tools([holder["load_spec"]])

    result = asyncio.run(core.run("安装并调用外部工具"))
    assert result.final_text == "done"
    assert "external_action" not in model.seen_tool_names[0]
    assert "external_action" in model.seen_tool_names[1]


def test_midloop_registry_removal_removes_tool_from_next_model_call() -> None:
    def _stale_tool() -> str:
        return "stale"

    def _drop_tool() -> str:
        return "drop"

    holder: dict[str, object] = {}

    def _drop_and_return() -> str:
        holder["reg"]._tools.pop("_stale_tool", None)
        return "dropped"

    model = _RecordingModel([
        ModelResponse(content="", tool_calls=[
            ToolCallRequest(id="c1", name="_drop_and_return", arguments={})
        ]),
        ModelResponse(content="removed"),
    ])
    core = AgentCore(model, auto_approve_tools=True)
    holder["reg"] = core.registry
    core.register_tools([build_spec(_stale_tool), build_spec(_drop_and_return)])

    result = asyncio.run(core.run("移除工具"))
    assert result.final_text == "removed"
    assert "_stale_tool" in model.seen_tool_names[0]
    assert "_stale_tool" not in model.seen_tool_names[1]
