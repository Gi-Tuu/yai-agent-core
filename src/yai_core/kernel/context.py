from __future__ import annotations

import json
import re
from functools import lru_cache

from yai_core.types import (
    ChatMessage,
    ImagePart,
    ResourcePart,
    flatten_content_blocks,
)

#: 一张图片在上下文里的**估算成本**（字符口径）。图片的真实 token 成本远高于它
#: 渲染出来的占位文本长度——按占位长度计账，等于"图片不占预算"，长会话里会被
#: 悄悄塞满。这个值是**保守代理**（不是精确计费）：一张图约 1k–4k token 量级。
IMAGE_CONTEXT_COST_CHARS = 4000

#: token 口径下的一张图片估算成本（约 1k token 量级，保守代理）。
IMAGE_CONTEXT_COST_TOKENS = 1000

_CJK_RE = re.compile(
    "[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7a3\u1100-\u11ff]"
)


def estimate_tokens(text: str) -> int:
    """粗估文本 token 数（无 tokenizer 的启发式，宿主大窗口预算用）。

    口径：CJK 字符约 1 字 1 token，其余字符约 4 字 1 token（英文/代码常见量级）。
    这是预算触发口径而非计费口径：误差 ±30% 量级，只用于决定何时压缩/裁剪，
    不用于向用户报账。空串 → 0。
    """
    if not text:
        return 0
    try:
        return _estimate_tokens_cached(text)
    except TypeError:
        # 不可哈希的异常输入回退无缓存计算，保持与原版一致的行为。
        cjk = len(_CJK_RE.findall(text))
        other = len(text) - cjk
        return cjk + (other + 3) // 4


@lru_cache(maxsize=16384)
def _estimate_tokens_cached(text: str) -> int:
    # 纯函数：同一文本在上下文裁剪/压缩选区多轮求和中被重复扫描，
    # 加有界 LRU 缓存消除每轮对全部历史消息的全量正则 findall（结果与原版逐位相等）。
    cjk = len(_CJK_RE.findall(text))
    other = len(text) - cjk
    return cjk + (other + 3) // 4


def message_cost(
    message: ChatMessage, *, image_cost_chars: int = IMAGE_CONTEXT_COST_CHARS
) -> int:
    """一条消息在上下文预算里的成本（字符口径）。

    总量、硬裁剪扣减、摘要压缩选区必须共用这一个函数：只让总量计入 parts，
    裁剪与压缩却还按 ``content`` 计算，会让长片段"看起来不占预算"——图片被
    无谓多删、纯文本片段则可能永远触发不了摘要。

    ``tool_calls`` 的参数体量同样按字符口径计入：模型生成的工具参数（例如
    ``create_code_tool`` 里的整段代码）可能远大于正文；只算 ``content`` 会让
    ``Context.max_chars`` 这道"最终安全网"被工具参数击穿。
    """
    total = len(message.content)
    if message.tool_calls:
        total += len(
            json.dumps(message.tool_calls, ensure_ascii=False, default=str)
        )
    for part in getattr(message, "parts", None) or ():
        if isinstance(part, ImagePart):
            total += image_cost_chars
        elif isinstance(part, ResourcePart):
            total += len(part.uri) + len(part.name)
        else:
            total += len(getattr(part, "text", ""))
    return total


def message_cost_tokens(
    message: ChatMessage, *, image_cost_tokens: int = IMAGE_CONTEXT_COST_TOKENS
) -> int:
    """一条消息的 token 估算成本（与 :func:`message_cost` 同结构，仅换计量）。"""
    total = estimate_tokens(message.content)
    if message.tool_calls:
        total += estimate_tokens(
            json.dumps(message.tool_calls, ensure_ascii=False, default=str)
        )
    for part in getattr(message, "parts", None) or ():
        if isinstance(part, ImagePart):
            total += image_cost_tokens
        elif isinstance(part, ResourcePart):
            total += estimate_tokens(part.uri) + estimate_tokens(part.name)
        else:
            total += estimate_tokens(getattr(part, "text", ""))
    return total


class Context:
    """单次运行的对话上下文。

    超预算有两层处理：
    - :meth:`enforce_budget`（硬裁剪，同步、零依赖、确定性）：直接丢弃最旧整轮，
      是最终安全网，``trim_on_add`` 时由 ``add`` 触发，也供摘要压缩失败时回退；
    - 摘要压缩（见 ``kernel/compaction.py``，需模型、异步）：把旧轮压成一条摘要，
      保留要点，经 :meth:`replace_range` 替换。

    ``trim_on_add=False`` 供启用压缩的内核使用：追加时不抢先删旧轮，让压缩器
    先看到完整历史；调用方必须在模型调用前自行 :meth:`enforce_budget` 兜底。
    """

    def __init__(
        self,
        system_prompt: str,
        *,
        max_chars: int = 24000,
        image_cost_chars: int = IMAGE_CONTEXT_COST_CHARS,
        trim_on_add: bool = True,
        max_tokens: int = 0,
        image_cost_tokens: int = IMAGE_CONTEXT_COST_TOKENS,
    ) -> None:
        self.max_chars = max_chars
        self.image_cost_chars = image_cost_chars
        # token 预算（>0 启用，与字符预算互斥口径）：启用时裁剪/压缩触发按
        # message_cost_tokens 计量，max_chars 仅作兼容保留。
        self.max_tokens = max_tokens
        self.image_cost_tokens = image_cost_tokens
        self.trim_on_add = trim_on_add
        self.messages: list[ChatMessage] = [ChatMessage(role="system", content=system_prompt)]
        # 固定开销 token（如 tools JSON Schema、瞬态状态块）：不计入 messages 列表本身，
        # 但超预算裁剪与压缩判定时由 budget_usage() 一并纳入（默认 0 保持旧口径）。
        self.overhead_tokens: int = 0

    def add(self, message: ChatMessage) -> None:
        self.messages.append(message)
        if self.trim_on_add:
            self.enforce_budget()

    def total_chars(self) -> int:
        """当前全部消息的字符总量（朴素口径，用于触发压缩/裁剪）。

        多模态片段按**真实成本口径**计入：图片按 :data:`IMAGE_CONTEXT_COST_CHARS`
        记（而不是它那段占位文本的长度——那会让"图片不占预算"），文本片段按实际
        长度，资源引用按其元数据长度（很小）。
        """
        return sum(
            message_cost(message, image_cost_chars=self.image_cost_chars)
            for message in self.messages
        )

    def replace_range(self, start: int, end: int, summary: ChatMessage) -> None:
        """用一条摘要消息替换半开区间 ``[start, end)``。

        system 消息（index 0）永留，因此 ``start`` 不得小于 1；``end`` 之后的
        消息（最近完整轮）原样保留。调用方必须保证区间对齐轮首、不切断
        assistant(tool_calls)/tool 配对。
        """
        if start < 1:
            raise ValueError("替换起点不能早于 system 消息（index 0）")
        if end <= start:
            raise ValueError("替换区间终点必须大于起点")
        self.messages = [*self.messages[:start], summary, *self.messages[end:]]

    def _cost_of(self, message: ChatMessage) -> int:
        if self.max_tokens > 0:
            return message_cost_tokens(message, image_cost_tokens=self.image_cost_tokens)
        return message_cost(message, image_cost_chars=self.image_cost_chars)

    @property
    def budget(self) -> int:
        """当前生效预算（token 口径优先，与 _cost_of 同口径）。"""
        return self.max_tokens or self.max_chars

    def total_cost(self) -> int:
        """当前全部消息在生效口径下的总量（触发压缩/裁剪用）。"""
        return sum(self._cost_of(m) for m in self.messages)

    def budget_usage(self) -> int:
        """消息总量 + 固定工具 schema/瞬态开销，用于真实窗口预算判定。"""
        extra = int(self.overhead_tokens or 0) if self.max_tokens > 0 else 0
        return self.total_cost() + max(0, extra)

    def enforce_budget(self) -> None:
        """硬裁剪：超预算时丢弃最旧的整轮历史；system 永留，至少保留最后一轮。

        v0.3 修复：旧实现按下标逐个丢，可能从 assistant(tool_calls)/tool 配对中间
        切开，发给 OpenAI 兼容接口会直接 400。现改为把候补丢弃边界**向后对齐到
        轮首**（role == "user"），规则与 memory/retention.py 同源；为避免 kernel
        反向依赖 memory 包，这里保留一份私有实现，两处改动必须同步（第 13 章讲义）。
        候补边界之后没有新一轮时，宁可超预算也保留最后一轮（含其工具消息）。
        """
        total = self.budget_usage()
        i = 1
        while total > self.budget and i < len(self.messages) - 1:
            total -= self._cost_of(self.messages[i])
            i += 1
        if i <= 1:
            return
        aligned = i
        while aligned < len(self.messages) and self.messages[aligned].role != "user":
            aligned += 1
        if aligned >= len(self.messages):
            # 候补边界之后没有新一轮：保留最后一轮，不做裁剪。
            return
        self.messages = [self.messages[0], *self.messages[aligned:]]

    def llm_messages(
        self, *, multimodal: bool = True, transient_system: str = "",
        transient_at_tail: bool = False,
    ) -> list[dict]:
        """产出 OpenAI 兼容的消息字典列表。

        ``multimodal=False`` 时（后端不支持内容数组）**把片段降级成纯文本**：
        文本块原样保留，图片与资源引用换成一���说明"模型看不到它"的占位——
        宁可让模型明知道自己缺资料，也不要发一个后端不认的数组。

        ``transient_system`` 是**只进本次调用**的瞬态 system 块（宿主实时状态）：
        插在基础 system 之后、历史之前，不写入 ``messages``，因此不会被压缩、
        持久化或下一轮沿用。
        """
        tail_block = (
            f"\n\n<runtime_state>\n{transient_system.strip()}\n</runtime_state>"
            if transient_at_tail and transient_system.strip() else ""
        )
        out: list[dict] = []
        for index, message in enumerate(self.messages):
            payload = message.to_llm_dict()
            if not multimodal and isinstance(payload.get("content"), list):
                payload["content"] = flatten_content_blocks(payload["content"])
            out.append(payload)
            if (
                not tail_block and index == 0 and transient_system.strip()
                and message.role == "system"
            ):
                out.append({"role": "system", "content": transient_system})
        if tail_block and out:
            last = out[-1]
            content = last.get("content")
            if isinstance(content, str):
                last["content"] = content + tail_block
            elif isinstance(content, list):
                last["content"] = [*content, {"type": "text", "text": tail_block}]
            else:
                last["content"] = tail_block.lstrip()
        elif transient_system.strip() and not out:
            out.append({"role": "system", "content": transient_system})
        return out
