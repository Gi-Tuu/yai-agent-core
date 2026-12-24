"""Core 预算计入工具 schema 固定开销与瞬态状态尾部注入（opt-in）测试。"""
from __future__ import annotations

from yai_core.kernel.compaction import CompactionPolicy, select_compaction_range
from yai_core.kernel.context import Context, estimate_tokens
from yai_core.types import ChatMessage


def _big_msgs(rounds: int) -> list[ChatMessage]:
    out = []
    for i in range(rounds):
        out.append(ChatMessage(role="user", content=f"第{i}轮问题 " + "字" * 200))
        out.append(ChatMessage(role="assistant", content=f"第{i}轮回答 " + "答" * 300))
    return out


def test_budget_usage_includes_overhead_and_enforce_budget_respects_it():
    ctx = Context("system", max_tokens=100000, trim_on_add=False)
    for m in _big_msgs(4):
        ctx.add(m)
    msg_cost = ctx.total_cost()
    # 让开销小于硬预算，但“开销 + 全量消息”超预算、“开销 + 末轮”不超预算
    ctx.max_tokens = msg_cost + 800
    ctx.overhead_tokens = msg_cost - 200
    assert ctx.budget_usage() == msg_cost + msg_cost - 200
    assert (ctx.total_cost() - ctx.budget_usage()) == -(msg_cost - 200)  # 差值恰为 overhead
    assert ctx.budget_usage() > ctx.max_tokens
    ctx.enforce_budget()
    # 应丢掉若干旧轮，至少保留最后一轮（>= 1 个 user + 1 个 assistant + system）
    assert 3 <= len(ctx.messages) < 9


def test_select_compaction_range_extra_cost_triggers_token_watermark():
    msgs = [ChatMessage(role="system", content="s")] + _big_msgs(8)
    # 消息本身 token 低于 900 阈值（单条约几百 token? 用实际 estimate 断言阈值关系）
    policy = CompactionPolicy(max_tokens=4000, keep_recent_rounds=2)
    from yai_core.kernel.context import message_cost_tokens
    msg_tokens = sum(message_cost_tokens(m) for m in msgs)
    policy = CompactionPolicy(max_tokens=msg_tokens + 500, keep_recent_rounds=2)
    assert select_compaction_range(msgs, policy) is None
    assert select_compaction_range(msgs, policy, extra_cost_tokens=1000) is not None


def test_llm_messages_transient_at_tail_keeps_head_stable_and_no_writeback():
    ctx = Context("SYSTEM", max_tokens=100000)
    ctx.add(ChatMessage(role="user", content="第一问"))
    ctx.add(ChatMessage(role="assistant", content="第一答"))
    ctx.add(ChatMessage(role="user", content="第二问"))

    a = ctx.llm_messages(transient_system="步骤=1", transient_at_tail=True)
    b = ctx.llm_messages(transient_system="步骤=2", transient_at_tail=True)
    # 头部与历史前缀逐字节完全一致，只有末尾尾部块变化
    assert a[:-1] == b[:-1]
    assert a[-1]["content"].endswith("<runtime_state>\n步骤=1\n</runtime_state>")
    assert "步骤=1" not in str(ctx.messages[-1].content)  # 未写回持久上下文

    # 默认 False 保持旧的插在 index 1 system 行为
    old = ctx.llm_messages(transient_system="步骤=1")
    assert old[1] == {"role": "system", "content": "步骤=1"}


def test_estimate_tokens_nonzero_for_json_schema():
    assert estimate_tokens('{"type":"function","function":{"name":"web_search"}}') > 10
