"""离线测试：上下文摘要压缩（select 边界 / 摘要替换 / 失败回退 / loop 集成）。

全部用 ScriptedModel，不需要 API Key、不访问网络。
"""

import asyncio

import pytest

from yai_core import AgentCore, ModelResponse, ToolCallRequest, build_spec
from yai_core.kernel import CompactionPolicy
from yai_core.kernel.compaction import (
    compact_context,
    render_for_summary,
    select_compaction_range,
    split_compaction_segments,
    user_round_starts,
)
from yai_core.kernel.context import Context, estimate_tokens
from yai_core.memory import InMemoryStore
from yai_core.types import ChatMessage, EventType


class ScriptedModel:
    """按预设顺序返回响应的假模型；raises=True 时模拟模型异常。"""

    def __init__(self, responses=None, *, raises=False) -> None:
        self._responses = responses or []
        self._raises = raises
        self.calls = 0
        self.requests: list[list[dict]] = []

    async def achat(self, messages, tools=None, *, tier="standard"):
        self.calls += 1
        self.requests.append([dict(message) for message in messages])
        if self._raises:
            raise RuntimeError("model boom")
        if not self._responses:
            return ModelResponse(content="")
        return self._responses[min(self.calls - 1, len(self._responses) - 1)]


def _plain_round(prefix: str, *, n: int = 120) -> list[ChatMessage]:
    """一轮普通对话（user + assistant），内容足够长以触发低水位。"""
    return [
        ChatMessage(role="user", content=f"{prefix}-用户-" + "U" * n),
        ChatMessage(role="assistant", content=f"{prefix}-助手-" + "A" * n),
    ]


# ---------- select_compaction_range：纯函数边界 ----------

def test_select_none_under_limit() -> None:
    msgs = [
        ChatMessage(role="system", content="s"),
        ChatMessage(role="user", content="hi"),
        ChatMessage(role="assistant", content="yo"),
    ]
    assert select_compaction_range(msgs, CompactionPolicy()) is None


def test_select_none_when_too_few_rounds() -> None:
    msgs = [ChatMessage(role="system", content="s")]
    msgs += _plain_round("r1")
    msgs += _plain_round("r2")
    policy = CompactionPolicy(hard_max_chars=10, keep_recent_rounds=2)
    # 仅 2 轮、且都要完整保留 → 无法压缩。
    assert select_compaction_range(msgs, policy) is None


def test_select_range_keeps_last_n_rounds() -> None:
    msgs = [ChatMessage(role="system", content="s")]
    for i in range(4):
        msgs += _plain_round(f"r{i}")
    policy = CompactionPolicy(hard_max_chars=10, keep_recent_rounds=2)
    rng = select_compaction_range(msgs, policy)
    assert rng is not None
    start, end = rng
    # 边界都对齐 user 轮首，绝不从轮中间切。
    assert msgs[start].role == "user"
    assert msgs[end].role == "user"
    starts = user_round_starts(msgs)
    assert start == starts[0]
    assert end == starts[-2]  # 保留最后 2 个完整轮


def test_select_does_not_split_tool_pairs() -> None:
    msgs = [ChatMessage(role="system", content="s")]
    # 旧轮内含 assistant(tool_calls) + 对应 tool 结果。
    msgs += [
        ChatMessage(role="user", content="old1 " + "U" * 100),
        ChatMessage(
            role="assistant",
            content="",
            tool_calls=[
                {
                    "id": "t1",
                    "type": "function",
                    "function": {"name": "search", "arguments": "{}"},
                }
            ],
        ),
        ChatMessage(
            role="tool",
            content="result " + "R" * 100,
            tool_call_id="t1",
            name="search",
        ),
        ChatMessage(role="assistant", content="old1 done " + "A" * 80),
    ]
    msgs += _plain_round("mid")
    msgs += _plain_round("recent")
    policy = CompactionPolicy(hard_max_chars=10, keep_recent_rounds=1)
    rng = select_compaction_range(msgs, policy)
    assert rng is not None
    start, end = rng
    assert msgs[end].role == "user"
    # 压缩区间内每个 tool_calls 的对应 tool 消息也在区间内（一起进摘要，不孤立）。
    for i in range(start, end):
        if msgs[i].tool_calls:
            call_ids = {tc["id"] for tc in msgs[i].tool_calls}
            tool_ids = {
                msgs[j].tool_call_id
                for j in range(i + 1, end)
                if msgs[j].role == "tool"
            }
            assert call_ids <= tool_ids


# ---------- render_for_summary ----------

def test_render_includes_facts_and_tool() -> None:
    msgs = [
        ChatMessage(role="user", content="查天气"),
        ChatMessage(
            role="assistant",
            content="",
            tool_calls=[
                {
                    "id": "t1",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": "{}"},
                }
            ],
        ),
        ChatMessage(
            role="tool",
            content="晴 28℃",
            tool_call_id="t1",
            name="get_weather",
        ),
    ]
    text = render_for_summary(msgs, 0, 3)
    assert "查天气" in text
    assert "get_weather" in text
    assert "晴 28℃" in text


# ---------- compact_context：摘要替换与回退 ----------

def _long_context(n_rounds: int = 4) -> Context:
    # 大 max_chars：add 不触发硬裁剪；压缩完全由独立 policy 触发。
    ctx = Context("系统提示", max_chars=1_000_000)
    for i in range(n_rounds):
        for msg in _plain_round(f"r{i}"):
            ctx.add(msg)
    return ctx


def test_compact_none_under_limit_and_no_model_call() -> None:
    ctx = Context("s")
    ctx.add(ChatMessage(role="user", content="hi"))
    model = ScriptedModel([ModelResponse(content="x")])
    assert asyncio.run(compact_context(ctx, model, CompactionPolicy())) is None
    assert model.calls == 0


def test_compact_replaces_old_keeps_recent() -> None:
    ctx = _long_context(4)
    model = ScriptedModel([ModelResponse(content="这是压缩摘要")])
    policy = CompactionPolicy(hard_max_chars=10, keep_recent_rounds=2)
    ev = asyncio.run(compact_context(ctx, model, policy))
    assert ev is not None
    assert ev.type == EventType.CONTEXT_COMPACTED
    # 原 system 仍在首位。
    assert ctx.messages[0].content == "系统提示"
    joined = "\n".join(m.content for m in ctx.messages)
    assert "这是压缩摘要" in joined
    # 最近 2 轮完整保留，旧 2 轮被替换。
    assert "r2" in joined and "r3" in joined
    assert "r0" not in joined and "r1" not in joined
    # system + 一条摘要 + 最近 2 轮（4 条）。
    assert len(ctx.messages) == 6
    assert ev.data["summary_chars"] == len("这是压缩摘要")
    assert ev.data["kept_recent_rounds"] == 2
    assert ev.data["compacted_messages"] == 4
    assert ev.data["compacted_chars"] > 0


def test_compact_model_error_falls_back_hard_trim() -> None:
    ctx = Context("s", max_chars=260)
    for i in range(4):  # 直接拼 messages，绕过 add 的即时裁剪。
        ctx.messages += _plain_round(f"r{i}")
    assert ctx.total_chars() > 260
    model = ScriptedModel(raises=True)
    policy = CompactionPolicy(hard_max_chars=10, keep_recent_rounds=2)
    before = len(ctx.messages)
    ev = asyncio.run(compact_context(ctx, model, policy))
    assert ev is None
    assert len(ctx.messages) < before  # 硬裁剪已兜底执行


def test_compact_empty_summary_falls_back_hard_trim() -> None:
    ctx = Context("s", max_chars=260)
    for i in range(4):
        ctx.messages += _plain_round(f"r{i}")
    model = ScriptedModel([ModelResponse(content="   ")])
    policy = CompactionPolicy(hard_max_chars=10, keep_recent_rounds=2)
    ev = asyncio.run(compact_context(ctx, model, policy))
    assert ev is None


# ---------- loop 集成：长历史触发压缩并正常收尾 ----------

def test_loop_emits_context_compacted_for_long_history() -> None:
    async def scenario():
        memory = InMemoryStore()
        for i in range(3):
            await memory.append_history(
                ChatMessage(role="user", content=f"旧任务{i} " + "U" * 80)
            )
            await memory.append_history(
                ChatMessage(role="assistant", content=f"旧答复{i} " + "A" * 80)
            )
        # 调用顺序：① 摘要压缩 ② 主任务最终答复。
        model = ScriptedModel(
            [
                ModelResponse(content="历史摘要XYZ"),
                ModelResponse(content="这是最终答复"),
            ]
        )
        policy = CompactionPolicy(hard_max_chars=300, keep_recent_rounds=1)
        core = AgentCore(model, memory=memory, context_compaction=policy)
        return await core.run("你好")

    result = asyncio.run(scenario())
    types = [e.type for e in result.events]
    assert EventType.CONTEXT_COMPACTED in types
    assert types[-1] == EventType.DONE
    assert result.final_text == "这是最终答复"


def test_loop_compaction_uses_dedicated_compaction_model() -> None:
    """C2：注入 compaction_model 后，摘要走专用小模型，主模型只做最终答复。"""

    async def scenario():
        memory = InMemoryStore()
        for i in range(3):
            await memory.append_history(
                ChatMessage(role="user", content=f"旧任务{i} " + "U" * 80)
            )
            await memory.append_history(
                ChatMessage(role="assistant", content=f"旧答复{i} " + "A" * 80)
            )
        summary_model = ScriptedModel([ModelResponse(content="专用模型摘要QWE")])
        main_model = ScriptedModel([ModelResponse(content="主模型最终答复")])
        policy = CompactionPolicy(hard_max_chars=300, keep_recent_rounds=1)
        core = AgentCore(
            main_model,
            memory=memory,
            context_compaction=policy,
            compaction_model=summary_model,
        )
        result = await core.run("你好")
        return result, main_model, summary_model

    result, main_model, summary_model = asyncio.run(scenario())
    types = [e.type for e in result.events]
    assert EventType.CONTEXT_COMPACTED in types
    assert result.final_text == "主模型最终答复"
    # 压缩恰好调用一次专用模型；主模型只被调一次（最终答复），没被借去做摘要。
    assert summary_model.calls == 1
    assert main_model.calls == 1


# ---------- CompactionPolicy.from_context_window：按比例水位工厂（C3） ----------


def test_from_context_window_default_ratios_match_defaults() -> None:
    # 40000 字符工作区 × 0.6 / 0.4 恰好等于无参默认 24000 / 16000（换算锚点）。
    assert CompactionPolicy.from_context_window(40_000) == CompactionPolicy()


def test_from_context_window_custom_ratios_and_rounds() -> None:
    p = CompactionPolicy.from_context_window(
        100_000, keep_recent_rounds=3, hard_ratio=0.5, target_ratio=0.25
    )
    assert p.hard_max_chars == 50_000
    assert p.target_chars == 25_000
    assert p.keep_recent_rounds == 3


@pytest.mark.parametrize(
    "kwargs",
    [
        {"chars": 0},
        {"chars": -1},
        {"chars": True},
        {"chars": 100_000, "hard_ratio": 0.4, "target_ratio": 0.5},  # 高低倒挂
        {"chars": 100_000, "hard_ratio": 0.5, "target_ratio": 0.5},  # 高低相等
        {"chars": 100_000, "hard_ratio": 1.2, "target_ratio": 0.4},  # 高水位 >1
        {"chars": 100_000, "target_ratio": 0.0},  # 低水位 0
        {"chars": 100_000, "keep_recent_rounds": 0},
        {"chars": 1},  # 窗口过小，按比例取整后高/低水位为 0
    ],
)
def test_from_context_window_rejects_invalid(kwargs) -> None:
    with pytest.raises(ValueError):
        CompactionPolicy.from_context_window(**kwargs)


# ---------- 先压缩、后硬裁剪：默认水位也要能触发（A3） ----------


async def _long_memory(rounds: int = 4) -> InMemoryStore:
    """4 轮 × 约 8000 字符，超过默认 24000 水位；首轮带可辨认事实。"""
    memory = InMemoryStore()
    await memory.append_history(
        ChatMessage(role="user", content="KEEP0 关键约束 " + "U" * 4000)
    )
    await memory.append_history(
        ChatMessage(role="assistant", content="EARLY_ASSISTANT 已记录 " + "A" * 4000)
    )
    for i in range(1, rounds):
        for msg in _plain_round(f"r{i}", n=4000):
            await memory.append_history(msg)
    return memory


def test_default_policy_compacts_before_hard_trim() -> None:
    async def scenario():
        model = ScriptedModel(
            [
                ModelResponse(content="摘要保留EARLY要点"),
                ModelResponse(content="最终答复"),
            ]
        )
        core = AgentCore(model, memory=await _long_memory(), context_compaction=True)
        return await core.run("继续处理"), model

    result, model = asyncio.run(scenario())
    assert EventType.CONTEXT_COMPACTED in [e.type for e in result.events]
    # 摘要模型看到最早一轮，而不是等它被 add 的即时硬裁剪删掉。
    summary_input = "\n".join(str(m.get("content", "")) for m in model.requests[0])
    assert "KEEP0" in summary_input and "EARLY_ASSISTANT" in summary_input
    # 主调用拿到摘要，最早一轮不再逐字出现。
    main_input = "\n".join(str(m.get("content", "")) for m in model.requests[-1])
    assert "摘要保留EARLY要点" in main_input
    assert "EARLY_ASSISTANT" not in main_input
    assert result.final_text == "最终答复"


def test_plan_compacts_before_planning_model_call() -> None:
    def search_notes(keyword: str) -> list:
        """搜索笔记。"""
        return []

    async def scenario():
        model = ScriptedModel(
            [
                ModelResponse(content="摘要保留EARLY要点"),
                ModelResponse(content="1. 搜索笔记\n2. 汇报"),
                ModelResponse(content="完成。"),
            ]
        )
        core = AgentCore(model, memory=await _long_memory(), context_compaction=True)
        core.register_tools([build_spec(search_notes)])
        return await core.run("先搜索笔记，然后汇报"), model

    result, model = asyncio.run(scenario())
    types = [e.type for e in result.events]
    assert types.index(EventType.CONTEXT_COMPACTED) < types.index(EventType.PLAN_CREATED)
    assert "EARLY_ASSISTANT" in "\n".join(
        str(m.get("content", "")) for m in model.requests[0]
    )
    plan_input = "\n".join(str(m.get("content", "")) for m in model.requests[1])
    assert "摘要保留EARLY要点" in plan_input
    assert "EARLY_ASSISTANT" not in plan_input


def test_policy_watermark_above_context_cap_still_compacts() -> None:
    """宿主把水位设得比 Context 硬上限还高时，仍要在硬裁剪之前触发压缩。"""

    async def scenario():
        model = ScriptedModel(
            [
                ModelResponse(content="摘要保留EARLY要点"),
                ModelResponse(content="最终答复"),
            ]
        )
        policy = CompactionPolicy(hard_max_chars=100_000, keep_recent_rounds=2)
        core = AgentCore(model, memory=await _long_memory(), context_compaction=policy)
        return await core.run("继续处理")

    result = asyncio.run(scenario())
    assert EventType.CONTEXT_COMPACTED in [e.type for e in result.events]


def test_large_tool_result_does_not_trim_before_compaction() -> None:
    def big() -> str:
        """返回大段内容。"""
        return "B" * 15_000

    async def scenario():
        memory = InMemoryStore()
        await memory.append_history(
            ChatMessage(role="user", content="KEEP0 早期任务 " + "U" * 3000)
        )
        await memory.append_history(
            ChatMessage(role="assistant", content="EARLY_ASSISTANT 收到 " + "A" * 3000)
        )
        for msg in _plain_round("r1", n=3000):
            await memory.append_history(msg)
        model = ScriptedModel(
            [
                ModelResponse(
                    content="",
                    tool_calls=[ToolCallRequest(id="t1", name="big", arguments={})],
                ),
                ModelResponse(content="摘要保留EARLY要点"),
                ModelResponse(content="最终答复"),
            ]
        )
        core = AgentCore(model, memory=memory, context_compaction=True)
        core.register_tools([build_spec(big)])
        return await core.run("搜索笔记里的项目内容"), model

    result, model = asyncio.run(scenario())
    assert EventType.CONTEXT_COMPACTED in [e.type for e in result.events]
    # 工具结果把总量推过水位后，压缩器仍能看到最早一轮。
    assert "EARLY_ASSISTANT" in "\n".join(
        str(m.get("content", "")) for m in model.requests[1]
    )


def _rounds_ctx(n: int) -> Context:
    ctx = Context("系统提示")
    for i in range(1, n + 1):
        for m in _plain_round(f"r{i}"):
            ctx.add(m)
    return ctx


class _DelayModel:
    """每段摘要固定延迟，用来量并行 vs 串行的墙钟差。"""

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.calls = 0
        self.requests: list[list[dict]] = []

    async def achat(self, messages, tools=None, *, tier="standard"):
        self.calls += 1
        self.requests.append([dict(message) for message in messages])
        await asyncio.sleep(self.delay)
        return ModelResponse(content=f"摘要-{self.calls}")


def test_split_segments_cover_range_and_align_to_rounds() -> None:
    """切段必须铺满 [start,end) 且每段从 user 轮首开始。"""
    ctx = _rounds_ctx(6)
    msgs = ctx.messages
    start, end = 0, len(msgs)
    segments = split_compaction_segments(msgs, start, end, 3)
    assert len(segments) == 3
    assert segments[0][0] == start
    assert segments[-1][1] == end
    for (_s1, e1), (s2, _e2) in zip(segments[:-1], segments[1:], strict=True):
        assert e1 == s2                      # 首尾相接，不漏不重
    for seg_start, _seg_end in segments[1:]:
        assert msgs[seg_start].role == "user"  # 段首对齐轮首

    assert split_compaction_segments(msgs, start, end, 1) == [(start, end)]


def test_parallel_compaction_runs_segments_concurrently() -> None:
    """parallel=3 时三段并发：调用次数对得上，墙钟明显短于串行。"""
    import time as _time

    async def run(parallel: int):
        ctx = _rounds_ctx(6)
        model = _DelayModel(0.05)
        policy = CompactionPolicy(
            hard_max_chars=200,
            target_chars=100,
            keep_recent_rounds=1,
            parallel=parallel,
        )
        started = _time.monotonic()
        event = await compact_context(ctx, model, policy)
        return event, _time.monotonic() - started, model, ctx

    event, elapsed, model, ctx = asyncio.run(run(3))
    assert event is not None
    assert event.type == EventType.CONTEXT_COMPACTED
    assert event.data["parallel_segments"] == 3
    assert model.calls == 3
    # 三段各 50ms：串行至少 150ms，并发应显著更短。
    assert elapsed < 0.13
    # 摘要按段顺序拼接在一条 system 消息里。
    system_msgs = [m for m in ctx.messages if m.role == "system"]
    assert system_msgs and "摘要-" in system_msgs[-1].content


def test_task_anchor_is_reinjected_after_history_is_trimmed() -> None:
    """原始任务被裁掉后，下一次模型调用会在 system 位把目标重新锚回来。"""
    from yai_core.channels.collect import CollectChannel
    from yai_core.kernel import AdaptiveRouter, AgentLoop
    from yai_core.policy import AllowlistPolicy
    from yai_core.tools import ToolExecutor, ToolRegistry

    model = ScriptedModel([ModelResponse(content="ok")])
    registry = ToolRegistry()
    channel = CollectChannel()
    loop = AgentLoop(
        model,
        registry,
        ToolExecutor(registry, AllowlistPolicy((), mode="auto"), channel),
        channel,
        InMemoryStore(),
        router=AdaptiveRouter(),
    )

    ctx = Context("系统提示", max_chars=400)
    task = "把这份长报告里第三季度的所有异常订单找出来并按金额排序，最后给出处理建议。"
    loop._current_task = task
    # 任务不在上下文里（被裁掉了）：锚点必须出现。
    for i in range(8):
        for m in _plain_round(f"r{i}", n=120):
            ctx.add(m)

    messages, _ = asyncio.run(loop._model_messages(ctx))
    # 瞬态 system 是插在基础 system 之后的独立消息。
    systems = [m["content"] for m in messages if m["role"] == "system"]
    assert any("【当前任务】" in text for text in systems)
    assert any(task[:40] in text for text in systems)


def test_task_anchor_absent_when_task_still_in_context() -> None:
    """任务还在上下文里时不重复注入，避免每轮白花 token。"""
    from yai_core.channels.collect import CollectChannel
    from yai_core.kernel import AdaptiveRouter, AgentLoop
    from yai_core.policy import AllowlistPolicy
    from yai_core.tools import ToolExecutor, ToolRegistry

    model = ScriptedModel([ModelResponse(content="ok")])
    registry = ToolRegistry()
    channel = CollectChannel()
    loop = AgentLoop(
        model,
        registry,
        ToolExecutor(registry, AllowlistPolicy((), mode="auto"), channel),
        channel,
        InMemoryStore(),
        router=AdaptiveRouter(),
    )

    ctx = Context("系统提示", max_chars=100_000)
    task = "统计本周新增订单数量。"
    loop._current_task = task
    ctx.add(ChatMessage(role="user", content=task))
    ctx.add(ChatMessage(role="assistant", content="好的"))

    messages, _ = asyncio.run(loop._model_messages(ctx))
    assert not any("【当前任务】" in m["content"] for m in messages)


# ---------- F8：并行摘要失败时取消并 await 其余段 ----------


class _FailingSegmentModel:
    """第 ``fail_call`` 段摘要直接失败；其余段稍慢，便于观察是否被取消。"""

    def __init__(self, fail_call: int) -> None:
        self.fail_call = fail_call
        self.started = 0
        self.finished = 0
        self.cancelled = 0

    async def achat(self, messages, tools=None, *, tier="standard"):
        self.started += 1
        index = self.started
        try:
            if index == self.fail_call:
                raise RuntimeError("segment boom")
            await asyncio.sleep(0.05)
            self.finished += 1
            return ModelResponse(content=f"摘要-{index}")
        except asyncio.CancelledError:
            self.cancelled += 1
            raise


@pytest.mark.parametrize("fail_call", [1, 2])
def test_parallel_compaction_failure_cancels_and_awaits_siblings(
    fail_call: int,
) -> None:
    """任一段失败后：兄弟段必须被取消并 await，不得留后台任务继续烧 token。"""

    async def scenario():
        ctx = _rounds_ctx(6)
        model = _FailingSegmentModel(fail_call)
        policy = CompactionPolicy(
            hard_max_chars=200,
            target_chars=100,
            keep_recent_rounds=1,
            parallel=3,
        )
        event = await compact_context(ctx, model, policy)
        pending = [
            task
            for task in asyncio.all_tasks()
            if task is not asyncio.current_task() and not task.done()
        ]
        return event, model, pending

    event, model, pending = asyncio.run(scenario())

    assert event is None  # 失败 → 回退硬裁剪
    assert model.started == 3
    # 两个兄弟段都已结束（完成或被取消），且没有残留 pending task。
    assert model.finished + model.cancelled == 2
    assert pending == []


# ---------- F10：上下文成本计入 assistant tool_calls 参数体量 ----------


def test_context_cost_counts_assistant_tool_call_arguments() -> None:
    from yai_core.kernel.context import message_cost

    payload = "x" * 4000
    message = ChatMessage(
        role="assistant",
        content="",
        tool_calls=[
            {
                "id": "c1",
                "type": "function",
                "function": {"name": "create_code_tool", "arguments": payload},
            }
        ],
    )
    assert message_cost(message) >= 4000

    ctx = Context("系统提示", max_chars=1000)
    ctx.add(ChatMessage(role="user", content="任务"))
    ctx.add(message)
    ctx.add(ChatMessage(role="user", content="下一轮"))
    ctx.enforce_budget()
    # 参数体量计入后，含大参数的旧轮会被整轮裁掉，不会超限带进模型。
    assert ctx.total_chars() <= ctx.max_chars
    assert [m.role for m in ctx.messages] == ["system", "user"]


# ---------- context_max_chars：大窗口预算透传（宿主接大窗口模型） ----------


def test_context_max_chars_large_budget_preserves_history() -> None:
    """调大预算后，超过旧默认 24000 的早期历史不再被硬裁剪。"""

    async def scenario(*, budget: int | None):
        memory = InMemoryStore()
        await memory.append_history(
            ChatMessage(role="user", content="EARLYMARKER " + "U" * 12000))
        await memory.append_history(
            ChatMessage(role="assistant", content="E" * 12000))
        await memory.append_history(
            ChatMessage(role="user", content="中期 " + "U" * 12000))
        await memory.append_history(
            ChatMessage(role="assistant", content="M" * 12000))
        model = ScriptedModel([ModelResponse(content="答")])
        kwargs = {} if budget is None else {"context_max_chars": budget}
        core = AgentCore(model, memory=memory, **kwargs)
        await core.run("你好")
        sent = "\n".join(str(m.get("content", "")) for m in model.requests[0])
        return sent, core.context_max_chars

    sent_default, default_budget = asyncio.run(scenario(budget=None))
    assert default_budget == 24000
    assert "EARLYMARKER" not in sent_default       # 旧默认：早期轮被裁掉
    sent_large, _ = asyncio.run(scenario(budget=200_000))
    assert "EARLYMARKER" in sent_large             # 大预算：完整保留


def test_context_max_chars_invalid_rejected() -> None:
    with pytest.raises(ValueError):
        AgentCore(ScriptedModel(), context_max_chars=0)


def test_estimate_tokens_heuristic() -> None:
    """token 估算口径:CJK 1 字≈1 token、其余 4 字≈1 token(ceil)。"""
    assert estimate_tokens("") == 0
    assert estimate_tokens("a" * 400) == 100
    assert estimate_tokens("字" * 100) == 100
    assert estimate_tokens("ab字" * 100) == 100 + 50


def _rounds(char: str, n_chars: int, rounds: int = 3) -> list[ChatMessage]:
    msgs = [ChatMessage(role="system", content="sys")]
    for _i in range(rounds):
        msgs.append(ChatMessage(role="user", content=char * n_chars))
        msgs.append(ChatMessage(role="assistant", content=char * n_chars))
    return msgs


def test_select_compaction_range_token_mode() -> None:
    """token 口径:英文长文字符超线但 token 未到 → 不压;CJK 同样字符数 → 压。"""
    policy = CompactionPolicy(keep_recent_rounds=1, max_tokens=20_000)
    en = _rounds("a", 9000)          # ~54k 字符 / ~13.5k token
    assert select_compaction_range(en, policy) is None
    # 字符口径对照:同文本在默认 hard_max_chars=24000 下会触发
    assert select_compaction_range(en, CompactionPolicy(keep_recent_rounds=1)) is not None
    cjk = _rounds("字", 9000)         # ~54k 字符 / ~54k token
    rng = select_compaction_range(cjk, policy)
    assert rng is not None
    start, end = rng
    assert cjk[start].role == "user" and cjk[end].role == "user"


def test_context_token_budget_enforce() -> None:
    """Context token 预算:硬裁剪按 token 估算丢最旧整轮,system 与最后一轮保留。"""
    ctx = Context("sys", max_tokens=250, trim_on_add=False)
    ctx.add(ChatMessage(role="user", content="OLD" + "a" * 397))       # 100 tok
    ctx.add(ChatMessage(role="assistant", content="b" * 400))          # 100 tok
    ctx.add(ChatMessage(role="user", content="NEW" + "c" * 397))       # 100 tok
    ctx.add(ChatMessage(role="assistant", content="d" * 400))          # 100 tok
    ctx.enforce_budget()
    texts = [m.content for m in ctx.messages]
    assert texts[0] == "sys"
    assert not any(t.startswith("OLD") for t in texts)
    assert any(t.startswith("NEW") for t in texts)


def test_context_max_tokens_plumbing_and_validation() -> None:
    """AgentCore 配置链:context_max_tokens 透传到 loop,负数被拒。"""
    core = AgentCore(ScriptedModel(), context_max_tokens=5000)
    assert core.context_max_tokens == 5000
    assert core._loop.context_max_tokens == 5000
    assert AgentCore(ScriptedModel()).context_max_tokens == 0
    with pytest.raises(ValueError):
        AgentCore(ScriptedModel(), context_max_tokens=-1)
